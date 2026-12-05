"""
BrandVerita Generation API (Modal + FastAPI) — v6.

Phase 1 modularization. This file is now a THIN ENTRY POINT: Modal app
definition, web routes, request parsing, and dispatch. All logic lives in:

    supabase_rest.py          — Supabase REST helpers (httpx only)
    jwks_auth.py              — ES256 JWKS token verification (comfy-ui issuer,
                                plus optional extra issuers from
                                EXTRA_JWT_ISSUER_URLS, e.g. the Studio project)
    registry.py               — workflow registry: gates, hashing, safe views
    stale_jobs.py             — closes orphaned non-terminal jobs on polling GET
    jobs.py                   — job state machine + background orchestration
    assets.py                 — Phase 2A: private generation-asset lifecycle
    advanced.py               — Phase 2B WP0: shared Image Transformation
                                Framework v1 (param parsing, asset gates,
                                eval-run writer). No candidate dispatch in WP0.
    adapters/modal_comfyui.py — Flux graph (verbatim from v5) + worker dispatch
    adapters/replicate.py     — Phase 2 stub, refuses dispatch
    adapters/bfl_api.py       — interface-only stub, refuses dispatch

Deploy the whole folder (all sibling modules are bundled automatically):

    modal deploy api.py

WHAT V6 ADDS
------------
- Workflow registry: dispatch is resolved and gated through
  public.workflow_definitions (status, allowed_envs, commercial_status,
  allowed_dimensions, input_schema). Unknown workflow -> 400
  unsupported_workflow; inactive/non-approved -> 403 workflow_unavailable /
  workflow_not_commercially_approved.
- Backward compatibility: the legacy request shape (flat fields, workflow_id
  "flux-schnell-txt2img-v1") maps to registry key flux_text_to_image:v1 and
  behaves exactly as v5. The new structured shape ({workflow_id,
  workflow_version, inputs}) is also accepted.
- Jobs are stamped with workflow_version, provider, provider_model,
  workflow_config_hash, worker_version, queued_at/started_at.
- Job state machine gains dispatching / uploading_output (failed jobs also
  carry error_category + internal_error_ref).
- Identity: ES256 access tokens are verified locally against the comfy-ui
  JWKS; any failure falls back to the v5 Supabase Auth REST check.
- GET /v1/workflows: safe, server-filtered registry view (no raw graphs,
  provider references, model paths, or deployment internals).
- Phase 2B WP0: POST /v1/generations accepts source_asset_id / output_preset /
  params ONLY for registry rows with requires_source_asset=true. Every such
  request is gated through advanced.resolve_advanced_request (flags, allow-
  list, asset ownership/readiness/expiry, strict enum params). No candidate
  exists in WP0, so advanced dispatch always stops at a gate failure; the
  Flux text-to-image path is byte-equivalent to Phase 2A.
- Job lineage: source_asset_id, output_preset, request_params are persisted
  on the job row and echoed by GET /v1/generations/{job_id}.

Behavior preserved from v5: CORS error handling, idempotency replay, signed
result URLs, dispatch failure marking the job failed with a 503.

Requires the Modal secret `brandverita-supabase-comfy-ui` containing:
    SUPABASE_URL
    SUPABASE_SERVICE_ROLE_KEY
"""

import inspect
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

import modal
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

import advanced
import assets
import jwks_auth
import jobs
import registry
import stale_jobs
import supabase_rest
from adapters import (
    bfl_api,
    bfl_editorial_layout,
    bfl_outpaint,
    bfl_product_scene,
    modal_comfyui,
    modal_research_outpaint,
    replicate,
)


APP_NAME = os.environ.get("MODAL_APP_NAME", "brandverita-api-v6")
app = modal.App(APP_NAME)

supabase_secret = modal.Secret.from_name("brandverita-supabase-comfy-ui")
# Module B research credential (BFL_API_KEY). Attached ONLY to the product-scene
# background function — never to the web app, so no request path can read it.
bfl_secret = modal.Secret.from_name("bfl-research-2b")
# Prompt-enhance test (OPENROUTER_API_KEY). Attached to the web app only, because
# the enhance endpoint runs inline. Secret object name overridable at deploy time.
openrouter_secret = modal.Secret.from_name(
    os.environ.get("OPENROUTER_SECRET_NAME", "enhanced-prompt")
)


# httpx only — no supabase-py, so nothing here can fail at import/construction time.
api_image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "fastapi==0.115.6",
        "uvicorn==0.34.0",
        "pydantic==2.10.4",
        "httpx==0.28.1",
        "modal",
        "PyJWT==2.10.1",
        "cryptography==44.0.0",
        "pillow==11.0.0",
    )
    .add_local_file("jwks_auth.py", "/root/jwks_auth.py", copy=True)
    .add_local_file("supabase_rest.py", "/root/supabase_rest.py", copy=True)
    .add_local_file("registry.py", "/root/registry.py", copy=True)
    .add_local_file("jobs.py", "/root/jobs.py", copy=True)
    .add_local_file("assets.py", "/root/assets.py", copy=True)
    .add_local_file("usage.py", "/root/usage.py", copy=True)
    .add_local_file("advanced.py", "/root/advanced.py", copy=True)
    .add_local_file("outpaint_geometry.py", "/root/outpaint_geometry.py", copy=True)
    .add_local_file("scene_presets.py", "/root/scene_presets.py", copy=True)
    .add_local_file("prompt_layers.py", "/root/prompt_layers.py", copy=True)
    .add_local_file("stale_jobs.py", "/root/stale_jobs.py", copy=True)
    .add_local_file("prompt_enhance.py", "/root/prompt_enhance.py", copy=True)
    .add_local_file("editorial_presets.py", "/root/editorial_presets.py", copy=True)
    .add_local_file("editorial_typography.py", "/root/editorial_typography.py", copy=True)
    .add_local_dir("adapters", "/root/adapters", copy=True)
    # Module C typefaces (SIL OFL), loaded by editorial_typography at
    # os.path.dirname(__file__)/fonts — i.e. /root/fonts inside the image.
    .add_local_dir("fonts", "/root/fonts", copy=True)
    # Staging research flags. This deployment is isolated from Studio and the
    # main app (allowed_envs=[staging], internal registry visibility, Lab
    # allow-list), so the advanced modules stay on rather than requiring a
    # redeploy per test. Production dispatch is still refused by the registry:
    # commercial_status=research_only + production_enabled=false.
    .env(
        {
            "ADVANCED_WORKFLOWS_ENABLED": "true",
            "OUTPAINT_EVAL_ENABLED": "true",
            "MODULE_A_ENABLED": "true",
            # Module B (product scene) is a hosted-provider module: two separate
            # switches must be on before any request can leave this deployment.
            "MODULE_B_ENABLED": "true",
            "PRODUCT_SCENE_EVAL_ENABLED": "true",
            # Module C (editorial layout) — same hosted-provider discipline.
            "MODULE_C_ENABLED": "true",
            "EDITORIAL_LAYOUT_EVAL_ENABLED": "true",
            "HOSTED_PROVIDER_DISPATCH_ENABLED": "true",
            "PROVIDER_BFL_ENABLED": "true",
            "PROVIDER_REPLICATE_ENABLED": "false",
            # Studio Supabase project whose login tokens this staging API also
            # accepts (JWKS only; audience "authenticated"). Public URL; keys
            # are fetched from {base}/auth/v1/.well-known/jwks.json. Read by
            # jwks_auth.issuer_bases(). Comma-separated if more are ever added.
            "EXTRA_JWT_ISSUER_URLS": "https://bowhzbhwrflbsefxpucn.supabase.co",
        }
    )
)


ALLOWED_ORIGINS = [
    "https://brandverita-image-lab.netlify.app",
    "https://lab.brandverita.com",
    "https://app.brandverita.io",
    "https://id-preview--b2d8d333-eb4f-49b0-8086-f5764b1a4938.lovable.app",
    "https://id-preview--b64be2b1-6229-4e5a-9db3-93ec98ded2cf.lovable.app",
    "http://localhost:8080",
]

API_VERSION = "v6"

ADAPTERS = {
    "modal_comfyui": modal_comfyui,
    "modal_research_2b": modal_research_outpaint,
    "bfl_outpaint": bfl_outpaint,
    "bfl_product_scene": bfl_product_scene,
    "bfl_editorial_layout": bfl_editorial_layout,
    "replicate": replicate,
    "bfl_api": bfl_api,
}


web_app = FastAPI(title="BrandVerita Generation API")

web_app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


def _cors_headers(request: Request) -> dict:
    """CORS headers for hand-built error responses.

    Starlette's CORSMiddleware cannot decorate a response produced by an
    unhandled exception, which is exactly how the browser lost the real status
    before. Errors below therefore carry the headers themselves.
    """
    origin = request.headers.get("origin")
    if origin in ALLOWED_ORIGINS:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


@web_app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "error_message": str(exc.detail)},
        headers=_cors_headers(request),
    )


@web_app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Log the type only — never prompts, tokens, or payloads.
    print(f"unhandled_error path={request.url.path} type={type(exc).__name__}")
    return JSONResponse(
        status_code=500,
        content={
            "detail": "internal_error",
            "error_code": "internal_error",
            "error_message": "Service temporarily unavailable. Please retry in a moment.",
        },
        headers=_cors_headers(request),
    )


class GenerationInputs(BaseModel):
    """Normalized workflow inputs — identical limits for legacy and structured
    request shapes; the registry's input_schema is enforced on top."""

    prompt: str = Field(min_length=1, max_length=2000)
    negative_prompt: str = Field(default="", max_length=1000)
    width: int = 1024
    height: int = 1024
    seed: Optional[int] = None
    idempotency_key: str = Field(min_length=1, max_length=200)


def advanced_preset_size(module: str, output_preset: str) -> tuple[int, int]:
    """Canvas size for an advanced request — resolved from the server-owned
    preset table for that module, never from the request body."""
    if module == "product_scene":
        import scene_presets

        return scene_presets.resolve_output_preset(output_preset)
    if module == "editorial_layout":
        import editorial_presets

        return editorial_presets.resolve_output_preset(output_preset)

    import outpaint_geometry

    return outpaint_geometry.resolve_preset(output_preset)



class JobResponse(BaseModel):
    job_id: str
    status: str
    workflow_id: str
    workflow_version: Optional[str] = None
    provider: Optional[str] = None
    provider_model: Optional[str] = None
    workflow_config_hash: Optional[str] = None
    progress: Optional[int] = None
    result_url: Optional[str] = None
    output_path: Optional[str] = None
    modal_call_id: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    seed: Optional[int] = None
    queued_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    # Phase 2B WP0 lineage fields (null for Flux text-to-image jobs).
    source_asset_id: Optional[str] = None
    output_asset_id: Optional[str] = None
    output_preset: Optional[str] = None
    request_params: Optional[dict] = None


# ---------------------------------------------------------------------------
# Auth: JWKS first, Supabase Auth REST fallback (v5 behavior)
# ---------------------------------------------------------------------------

def _verify_via_auth_api(token: str, url: str, key: str) -> str:
    import httpx

    try:
        response = httpx.get(
            f"{url}/auth/v1/user",
            headers={"apikey": key, "Authorization": f"Bearer {token}"},
            timeout=15.0,
        )
    except Exception as exc:
        print(f"auth_transport_error type={type(exc).__name__}")
        raise HTTPException(
            status_code=500,
            detail="auth_backend_unavailable: could not reach Supabase auth",
        )

    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="token_invalid: token rejected by Supabase")
    if response.status_code >= 500:
        raise HTTPException(
            status_code=500,
            detail="auth_backend_unavailable: Supabase auth returned an error",
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=500,
            detail=f"auth_backend_unavailable: unexpected auth status {response.status_code}",
        )

    try:
        user_id = response.json().get("id")
    except Exception:
        user_id = None
    if not user_id:
        raise HTTPException(status_code=401, detail="token_invalid: no user for this token")
    return str(user_id)


def get_verified_user_id(authorization: Optional[str] = Header(default=None)) -> str:
    """Resolve the caller's user id, keeping the three failure kinds distinct.

    401 token_missing            — no Authorization: Bearer header arrived.
    401 token_invalid            — the token could not be verified.
    500 auth_backend_unavailable — this service cannot reach or configure Supabase.

    Verification order: local JWKS check against the comfy-ui ES256 issuer
    first; any failure (legacy HS256 tokens, JWKS fetch issues) falls back to
    the Supabase /auth/v1/user check so existing sessions keep working.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="token_missing: no bearer token in request")

    token = authorization[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status_code=401, detail="token_missing: empty bearer token")

    url, key = supabase_rest.supabase_config()

    user_id = jwks_auth.verify_via_jwks(token, url)
    if user_id:
        return user_id

    # The REST fallback can only check tokens against the primary (comfy-ui)
    # project — this service holds no anon key for extra issuers. A token that
    # names a configured extra issuer resolves to token_invalid here rather
    # than a misleading cross-project REST rejection that reads as "session
    # expired". Primary-issuer tokens that failed JWKS (e.g. legacy HS256) fall
    # through to the REST check exactly as before.
    issuer_base = jwks_auth.token_issuer_base(token)
    if issuer_base and issuer_base in jwks_auth.extra_issuer_bases():
        raise HTTPException(status_code=401, detail="token_invalid: token rejected by issuer")

    return _verify_via_auth_api(token, url, key)


def _jwt_issuer_labels() -> list[str]:
    """Key-free issuer labels for /health (project refs only, never keys).

    Returns ["unavailable"] if the Supabase config cannot be read, so the
    health endpoint never fails on an auth-config lookup.
    """
    try:
        url, _key = supabase_rest.supabase_config()
        return jwks_auth.issuer_labels(url)
    except Exception:  # noqa: BLE001
        return ["unavailable"]


# ---------------------------------------------------------------------------
# Background orchestrator (Modal-wrapped; injected into the adapter)
# ---------------------------------------------------------------------------

@app.function(image=api_image, secrets=[supabase_secret], timeout=3600)
def run_generation(
    job_id: str,
    user_id: str,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: Optional[int],
    provider: str = "modal_comfyui",
) -> None:
    jobs.run_generation(
        job_id=job_id,
        user_id=user_id,
        prompt=prompt,
        negative_prompt=negative_prompt,
        width=width,
        height=height,
        seed=seed,
        provider=provider,
    )


modal_comfyui.set_dispatcher(run_generation)


# Phase 2B WP1 — outpaint orchestration. Runs in the API app (it owns the
# Supabase service role and the storage bucket); the isolated research worker
# comfyui-research-worker-2b only ever receives bytes.
@app.function(image=api_image, secrets=[supabase_secret], timeout=1200)
def run_outpaint_job(job_id: str, user_id: str) -> None:
    modal_research_outpaint.run_outpaint(job_id=job_id, user_id=user_id)


modal_research_outpaint.set_dispatcher(run_outpaint_job)


# Phase 2B WP2 — Module B product scene orchestration. Hosted provider call, so
# this is the only function carrying the BFL credential.
@app.function(image=api_image, secrets=[supabase_secret, bfl_secret], timeout=900)
def run_product_scene_job(job_id: str, user_id: str) -> None:
    bfl_product_scene.run_product_scene(job_id=job_id, user_id=user_id)


bfl_product_scene.set_dispatcher(run_product_scene_job)


# Module C — editorial layout orchestration. Same hosted-provider isolation as
# WP2: this function and the product-scene one are the only carriers of the
# BFL credential.
@app.function(image=api_image, secrets=[supabase_secret, bfl_secret], timeout=900)
def run_editorial_layout_job(job_id: str, user_id: str) -> None:
    bfl_editorial_layout.run_editorial_layout(job_id=job_id, user_id=user_id)


bfl_editorial_layout.set_dispatcher(run_editorial_layout_job)


# Phase 2B WP1b — Module A Smart Resize on the hosted expand provider. Same
# isolation as WP2: this is the only other function carrying the BFL credential.
@app.function(image=api_image, secrets=[supabase_secret, bfl_secret], timeout=900)
def run_hosted_outpaint_job(job_id: str, user_id: str) -> None:
    bfl_outpaint.run_outpaint(job_id=job_id, user_id=user_id)


bfl_outpaint.set_dispatcher(run_hosted_outpaint_job)



# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@web_app.get("/health")
def health_check():
    # `version` and `dispatch` make it impossible to be unsure which build is
    # live: a deployed file without worker dispatch cannot report dispatch=True.
    registry_ok = True
    workflow_keys = []
    try:
        workflow_keys = sorted(
            f"{row['key']}:{row['version']}" for row in registry.load_registry()
        )
    except Exception as exc:  # noqa: BLE001
        registry_ok = False
        print(f"health_registry_error type={type(exc).__name__}")

    return {
        "status": "ok",
        "service": "brandverita-api",
        "app_name": APP_NAME,
        "version": API_VERSION,
        "dispatch": True,
        "environment": registry.ENVIRONMENT,
        "registry_ok": registry_ok,
        "workflows": workflow_keys,
        "worker_app": modal_comfyui.WORKER_APP,
        "worker_class": modal_comfyui.WORKER_CLASS,
        "assets": True,
        "assets_bucket": "generation-assets",
        "advanced_framework": True,
        # Module markers. Flag state is coarse on purpose: which module is armed,
        # never any credential or provider reference beyond the registry key.
        "outpaint_adapter": modal_research_outpaint.PROVIDER,
        "research_worker_app": modal_research_outpaint.WORKER_APP,
        "advanced_flags_enabled": advanced.advanced_enabled(),
        "modules": {
            "outpaint": advanced.module_flag("outpaint"),
            "product_scene": advanced.module_flag("product_scene"),
            "editorial_layout": advanced.module_flag("editorial_layout"),
        },
        "product_scene_adapter": bfl_product_scene.PROVIDER,
        "editorial_layout_adapter": bfl_editorial_layout.PROVIDER,
        "hosted_outpaint_adapter": bfl_outpaint.PROVIDER,
        "hosted_dispatch_enabled": bfl_product_scene.hosted_dispatch_enabled(),
        # Trusted JWT issuers, as short key-free labels (project refs only).
        # comfy-ui is always first; extras come from EXTRA_JWT_ISSUER_URLS.
        "jwt_issuers": _jwt_issuer_labels(),
    }



@web_app.get("/v1/auth/check")
def auth_check(user_id: str = Depends(get_verified_user_id)):
    """Cheap end-to-end auth probe: 200 means the bearer token verified."""
    return {"authenticated": True, "user_id": user_id}


@web_app.get("/v1/workflows")
def list_workflows(origin: str = "lab", user_id: str = Depends(get_verified_user_id)):
    """Safe, server-filtered registry view for authenticated users.

    origin=lab (default) returns the internal Lab view for this environment.
    origin=studio applies the shared studio-safe predicate plus an
    active-status check, so research_only / internal / not-production-enabled
    rows can never appear. Raw graphs, provider workflow references, model
    file paths, deployment references, and infrastructure internals are never
    returned for either origin.
    """
    resolved_origin = "studio" if str(origin).lower() == "studio" else "lab"
    return {
        "environment": registry.ENVIRONMENT,
        "origin": resolved_origin,
        "workflows": registry.list_visible_workflows(origin=resolved_origin),
    }


@web_app.get("/v1/prompt-layers")
def list_prompt_layers(user_id: str = Depends(get_verified_user_id)):
    """Brand-consistency layer catalog for text-to-image: keys, labels and short
    hints only. The wording behind each season/world stays server-side, which is
    what keeps a whole campaign visually consistent."""
    import prompt_layers

    return prompt_layers.public_catalog()


class EnhanceRequest(BaseModel):
    prompt: str


@web_app.post("/v1/prompts/enhance")
def enhance_prompt(body: EnhanceRequest, user_id: str = Depends(get_verified_user_id)):
    """Test buffer: returns an enhanced text prompt only. Starts no job, spends
    no image credit; the client sends the confirmed text to /v1/generations."""
    import prompt_enhance

    try:
        return prompt_enhance.enhance(body.prompt, user_id)
    except prompt_enhance.EnhanceError as e:
        raise HTTPException(status_code=e.status, detail=e.code)


@web_app.get("/v1/scene-presets")
def list_scene_presets(user_id: str = Depends(get_verified_user_id)):
    """Module B option catalog for the Lab UI: keys, labels and output presets
    only. The instruction text behind each scene stays server-side."""
    import scene_presets

    if not (advanced.advanced_enabled() and advanced.module_flag("product_scene")):
        raise HTTPException(status_code=403, detail="workflow_not_available")
    return {
        "scene_directions": scene_presets.public_catalog(),
        "background_styles": sorted(scene_presets.BACKGROUND_STYLES.keys()),
        "output_presets": sorted(scene_presets.OUTPUT_PRESETS.keys()),
        "preset_variants": list(scene_presets.PRESET_VARIANTS),
        "default_preset_variant": scene_presets.DEFAULT_PRESET_VARIANT,
    }


@web_app.get("/v1/editorial-presets")
def list_editorial_presets(user_id: str = Depends(get_verified_user_id)):
    """Module C option catalog for the Lab UI: looks, people options, output
    presets with their copy zones, type presets and copy limits only. The
    instruction wording and font files stay server-side."""
    import editorial_presets
    import editorial_typography

    if not (advanced.advanced_enabled() and advanced.module_flag("editorial_layout")):
        raise HTTPException(status_code=403, detail="workflow_not_available")
    catalog = editorial_presets.public_catalog()
    catalog["type"] = editorial_typography.public_type_catalog()
    return catalog


@web_app.get("/v1/research-options")
def list_research_options(user_id: str = Depends(get_verified_user_id)):
    """Enum-only staging evaluation knobs for the internal Lab UI. Selecting a
    value picks between server-owned constants; no wording is ever accepted."""
    if not advanced.advanced_enabled():
        raise HTTPException(status_code=403, detail="workflow_not_available")
    return {
        "outpaint": {
            "prompt_modes": list(advanced.OUTPAINT_PROMPT_MODES),
            "guidance": list(advanced.OUTPAINT_GUIDANCE_VALUES),
            "steps": list(advanced.OUTPAINT_STEPS_VALUES),
        },
        "product_scene": {
            "preset_variants": list(advanced.PRODUCT_SCENE_PRESET_VARIANTS),
        },
    }


@web_app.post("/v1/evaluations/{job_id}/score")
async def submit_score(
    job_id: str, request: Request, user_id: str = Depends(get_verified_user_id)
):
    """Record this reviewer's score for one of their own runs."""
    if not advanced.advanced_enabled():
        raise HTTPException(status_code=403, detail="workflow_not_available")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid_request: body must be JSON")
    saved = advanced.save_score(job_id=job_id, reviewer_user_id=user_id, payload=body or {})
    return {"score": saved}


@web_app.get("/v1/evaluations")
def list_evaluations(
    module: Optional[str] = None, user_id: str = Depends(get_verified_user_id)
):
    """This reviewer's scored runs plus a per-variant comparison summary."""
    if not advanced.advanced_enabled():
        raise HTTPException(status_code=403, detail="workflow_not_available")
    rows = advanced.list_scored_runs(reviewer_user_id=user_id, module=module)
    return {"scores": rows, "summary": advanced.summarize_scores(rows)}



@web_app.post("/v1/generations", response_model=JobResponse)
async def start_generation(request: Request, user_id: str = Depends(get_verified_user_id)):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid_request: body must be JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="invalid_request: body must be a JSON object")

    # Two shapes, one normalized input set:
    #   legacy     — flat fields, workflow_id "flux-schnell-txt2img-v1" (v5 clients)
    #   structured — {"workflow_id", "workflow_version"?, "inputs": {...}}
    workflow_id = body.get("workflow_id", "flux-schnell-txt2img-v1")
    workflow_version = body.get("workflow_version")
    nested_inputs = isinstance(body.get("inputs"), dict)
    raw_inputs = body.get("inputs") if nested_inputs else body
    if nested_inputs and not raw_inputs.get("idempotency_key"):
        # Structured callers may place idempotency_key next to "inputs" rather
        # than inside it; accept either position (nested value wins).
        top_level_key = body.get("idempotency_key")
        if top_level_key:
            raw_inputs = {**raw_inputs, "idempotency_key": top_level_key}

    # ------------------------------------------------------------------
    # Brand-consistency layers (text-to-image only).
    # A caller may send {"style": {"season", "world", "subject"}} instead of a
    # prompt. The prompt is then composed HERE from server-owned wording, so
    # the world block (the brand anchor) and the quality tail are byte-for-byte
    # identical on every run and no client can re-word them.
    # ------------------------------------------------------------------
    style_request = raw_inputs.get("style") if isinstance(raw_inputs, dict) else None
    if style_request is None and isinstance(body.get("style"), dict):
        style_request = body["style"]
    style_fingerprint = None
    if style_request is not None:
        import prompt_layers

        if not isinstance(style_request, dict):
            raise HTTPException(
                status_code=400, detail="invalid_request: style: must be an object"
            )
        if raw_inputs.get("prompt"):
            raise HTTPException(
                status_code=400,
                detail="invalid_request: style: send either a prompt or a style, not both",
            )
        try:
            width = int(raw_inputs.get("width") or 1024)
            height = int(raw_inputs.get("height") or 1024)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=400, detail="invalid_request: width/height: must be whole numbers"
            )
        try:
            composed = prompt_layers.compose(
                season=str(style_request.get("season") or ""),
                world=str(style_request.get("world") or ""),
                subject=style_request.get("subject") or "",
                width=width,
                height=height,
            )
            style_fingerprint = prompt_layers.fingerprint(
                season=str(style_request.get("season") or ""),
                world=str(style_request.get("world") or ""),
                width=width,
                height=height,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"invalid_request: style: {exc}")
        raw_inputs = {k: v for k, v in raw_inputs.items() if k != "style"}
        raw_inputs["prompt"] = composed

    row = registry.resolve_workflow(str(workflow_id), workflow_version)

    # ------------------------------------------------------------------
    # Phase 2B WP0: shared Image Transformation Framework gate.
    # Runs BEFORE the generic dispatch assertion and before GenerationInputs
    # parsing. Advanced rows are seeded draft/testing on purpose, so the
    # generic "workflow is not active" check would mask the framework's own
    # (stricter) refusal. resolve_advanced_request enforces a superset:
    # flags, module flag, research_only, staging env, internal visibility,
    # status in (draft, testing), asset ownership/readiness, envelope, params.
    # ------------------------------------------------------------------
    resolved_advanced = None
    if row.get("requires_source_asset"):
        resolved_advanced = advanced.resolve_advanced_request(
            workflow_key=row["key"],
            workflow_version=row["version"],
            source_asset_id=body.get("source_asset_id"),
            output_preset=body.get("output_preset"),
            params=body.get("params") or {},
            user_id=user_id,
            environment=registry.ENVIRONMENT,
        )
    else:
        registry.assert_dispatch_allowed(row, origin="lab")
        # Flux and other non-asset workflows: an asset must never be attached.
        if body.get("source_asset_id"):
            raise HTTPException(
                status_code=400,
                detail="invalid_request: This workflow does not accept a source asset.",
            )


    if resolved_advanced is not None:
        # Advanced (asset-to-asset) requests carry NO prompt and NO dimensions:
        # the canvas is derived server-side from the validated preset, and the
        # conditioning is a fixed constant in the pinned graph. We synthesize
        # the normalized input record from server-owned values only, so a
        # client can never smuggle text or geometry through this path.
        try:
            canvas_w, canvas_h = advanced_preset_size(
                resolved_advanced["module"], resolved_advanced["output_preset"]
            )

        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="invalid_request: This output preset is not allowed for the workflow.",
            )
        inputs = GenerationInputs(
            prompt="[server-owned transformation]",
            negative_prompt="",
            width=canvas_w,
            height=canvas_h,
            seed=None,
            idempotency_key=str(raw_inputs.get("idempotency_key") or uuid.uuid4()),
        )
    else:
        try:
            inputs = GenerationInputs(**raw_inputs)
        except ValidationError as exc:
            first = exc.errors()[0]
            # Name the offending field so a calling team can self-diagnose.
            # Field names and validation messages only — never values.
            loc = ".".join(str(part) for part in (first.get("loc") or ()))
            if loc and nested_inputs:
                loc = f"inputs.{loc}"
            message = first.get("msg", "invalid inputs")
            detail = f"invalid_request: {loc}: {message}" if loc else f"invalid_request: {message}"
            raise HTTPException(status_code=400, detail=detail)

        registry.validate_inputs(row, inputs)

    # Immutability tripwire: the DB trigger blocks edits to activated configs;
    # if a config_hash ever disagrees with a recompute, someone bypassed it.
    if registry.compute_config_hash(row) != row.get("config_hash"):
        print(f"config_hash_mismatch workflow={row.get('key')}:{row.get('version')}")

    existing = supabase_rest.rest_get(
        "generation_jobs",
        {
            "select": "*",
            "user_id": f"eq.{user_id}",
            "idempotency_key": f"eq.{inputs.idempotency_key}",
            "limit": 1,
        },
    )
    if existing:
        # Idempotent replay: return the current state, not a fresh "queued".
        return _job_response(existing[0], user_id)

    job_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "id": job_id,
        "user_id": user_id,
        "workflow_id": row["key"],
        "workflow_version": row["version"],
        "status": "queued",
        "progress": 0,
        "prompt": inputs.prompt,
        "negative_prompt": inputs.negative_prompt,
        "width": inputs.width,
        "height": inputs.height,
        "seed": inputs.seed,
        "idempotency_key": inputs.idempotency_key,
        "provider": row.get("provider"),
        "provider_model": row.get("provider_model"),
        "workflow_config_hash": row.get("config_hash"),
        "worker_version": row.get("worker_version"),
        "inputs": {
            "prompt": inputs.prompt,
            "negative_prompt": inputs.negative_prompt,
            "width": inputs.width,
            "height": inputs.height,
            "seed": inputs.seed,
        },
        "queued_at": now,
        "created_at": now,
    }
    if resolved_advanced is not None:
        # Persist the VALIDATED values returned by the framework gate, never
        # the raw request body. output_asset_id stays null until dispatch
        # completes (WP1/WP2).
        payload["source_asset_id"] = (resolved_advanced.get("asset") or {}).get("id")
        payload["output_preset"] = resolved_advanced.get("output_preset")
        payload["request_params"] = resolved_advanced.get("request_params") or {}
        payload["input_asset_ids"] = [(resolved_advanced.get("asset") or {}).get("id")]
        # No prompt is ever stored for a transformation job: the conditioning
        # lives in the pinned graph, not in user input.
        payload["prompt"] = None
        payload["inputs"] = {
            "output_preset": resolved_advanced.get("output_preset"),
            "params": resolved_advanced.get("request_params") or {},
        }
    if style_fingerprint is not None:
        # Provenance: which layer wording produced this picture. Hashes of the
        # server constants, never the wording itself.
        params = dict(payload.get("request_params") or {})
        params["style"] = style_fingerprint
        payload["request_params"] = params
        payload["inputs"] = {**payload["inputs"], "style": style_fingerprint}

    inserted = supabase_rest.rest_insert("generation_jobs", payload)
    if not inserted:
        raise HTTPException(status_code=500, detail="Could not create generation job")

    adapter = ADAPTERS.get(row.get("provider"))
    if adapter is None:
        jobs.patch_job(
            job_id,
            {
                "status": "failed",
                "error_code": "dispatch_failed",
                "error_category": "configuration",
                "error_message": "The image worker could not be started. Please retry.",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        raise HTTPException(
            status_code=503,
            detail="dispatch_failed: no adapter is registered for this workflow's provider.",
        )

    # Hand the job to the provider adapter only after the queued row exists. A
    # dispatch failure must mark the row failed — leaving it queued is exactly
    # what made the frontend poll for five minutes and then time out.
    try:
        provider_ref = adapter.submit_generation(
            {"job_id": job_id, "user_id": user_id},
            {
                "prompt": inputs.prompt,
                "negative_prompt": inputs.negative_prompt,
                "width": inputs.width,
                "height": inputs.height,
                "seed": inputs.seed,
            },
            row,
        )
        # An adapter declared `async def` returns an un-started coroutine here
        # instead of a call id: nothing was dispatched, yet no exception was
        # raised. That silently stranded every Flux job at "queued"
        # (2026-09-21). Only that case — an awaitable, or an empty string — is a
        # dispatch bug. A missing platform reference (None) means the worker was
        # started but exposed no id, and must NOT fail the run: treating it as a
        # failure broke every hosted module on 2026-09-22.
        if inspect.isawaitable(provider_ref):
            if hasattr(provider_ref, "close"):
                provider_ref.close()  # release the un-awaited coroutine
            raise RuntimeError(
                "adapter_returned_awaitable: "
                f"{type(provider_ref).__name__} — submit_generation must be a "
                "synchronous function returning the call id"
            )
        if isinstance(provider_ref, str) and not provider_ref.strip():
            raise RuntimeError("adapter_returned_empty_call_id")
        if provider_ref is None:
            provider_ref = "spawned"
        elif not isinstance(provider_ref, str):
            provider_ref = str(provider_ref)
        jobs.patch_job(
            job_id,
            # A literal fallback keeps NULL meaningful: after this deploy, a NULL
            # modal_call_id can only mean spawn never returned at all.
            {"modal_call_id": provider_ref, "status": "dispatching"},
        )
    except HTTPException:
        jobs.patch_job(
            job_id,
            {
                "status": "failed",
                "error_code": "dispatch_failed",
                "error_category": "configuration",
                "error_message": "The image worker could not be started. Please retry.",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        raise
    except Exception as exc:  # noqa: BLE001
        # The message, not just the type: a bare type name is not greppable
        # enough to diagnose a stall from the deployment logs.
        print(
            f"dispatch_failed job={job_id} type={type(exc).__name__} "
            f"detail={str(exc)[:300]}"
        )
        jobs.patch_job(
            job_id,
            {
                "status": "failed",
                "error_code": "dispatch_failed",
                "error_category": "dispatch",
                "error_message": "The image worker could not be started. Please retry.",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        raise HTTPException(
            status_code=503,
            detail="dispatch_failed: the image worker could not be started. Please retry.",
        )

    return _job_response(inserted[0], user_id)


def _job_response(row: dict, user_id: str) -> dict:
    """Job response plus a signed result_url for advanced-module outputs.

    Legacy flux jobs carry `output_path`; outpaint/product_scene instead store
    the result as a generation_assets row referenced by `output_asset_id`.
    Without this, `result_url` stayed null and clients showed an empty result.
    """
    payload = jobs.job_to_response_dict(row)
    if not payload.get("result_url") and row.get("status") == "completed":
        signed = advanced.output_result_url(row.get("output_asset_id"), user_id)
        if signed:
            payload["result_url"] = signed
    return payload


@web_app.get("/v1/generations/{job_id}", response_model=JobResponse)
def get_generation(job_id: str, user_id: str = Depends(get_verified_user_id)):
    rows = supabase_rest.rest_get(
        "generation_jobs",
        {"select": "*", "id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "limit": 1},
    )
    if not rows:
        raise HTTPException(status_code=404, detail="This generation job could not be found.")
    row = rows[0]
    # Sweep orphaned jobs: a redeploy kills the orchestrator mid-flight and
    # leaves non-terminal rows (e.g. uploading_output) with no live owner.
    stale = stale_jobs.stale_patch(row)
    if stale:
        jobs.patch_job(row["id"], stale)
        row = {**row, **stale}
    return _job_response(row, user_id)


@web_app.get("/v1/generations/{job_id}/result")
def refresh_result_url(job_id: str, user_id: str = Depends(get_verified_user_id)):
    rows = supabase_rest.rest_get(
        "generation_jobs",
        {
            "select": "id,status,output_path,output_asset_id",
            "id": f"eq.{job_id}",
            "user_id": f"eq.{user_id}",
            "limit": 1,
        },
    )
    if not rows:
        raise HTTPException(status_code=404, detail="This generation job could not be found.")

    job = rows[0]
    if job["status"] != "completed":
        raise HTTPException(status_code=409, detail="Generation result is not available.")

    if job.get("output_path"):
        signed_url = supabase_rest.sign_output_path(job["output_path"])
    else:
        signed_url = advanced.output_result_url(job.get("output_asset_id"), user_id)
    if not signed_url:
        raise HTTPException(status_code=500, detail="Could not create result URL.")
    return {"job_id": job_id, "result_url": signed_url}



# Phase 2A asset routes
web_app.include_router(
    assets.build_assets_router(get_verified_user_id)
)


@app.function(image=api_image, secrets=[supabase_secret, openrouter_secret])
@modal.asgi_app()
def fastapi_app():
    return web_app
