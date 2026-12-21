from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from config.settings import settings

from PIL import Image

from backend.media_engine.models import MediaGenerateRequest, MediaAssetResponse
from backend.media_engine.prompting import build_image_prompt
from backend.media_engine.providers.openai_images import OpenAIImagesProvider
from backend.media_engine.providers.gemini_images import GeminiNativeImageProvider
from backend.media_engine.providers.gemini_imagen import ImagenProvider
from backend.media_engine.providers.stability_v2beta import StabilityV2BetaConfig, StabilityV2BetaProvider, resolve_optional_image
from backend.media_engine.providers.renderer import PillowRenderer
from backend.media_engine.providers.stable_diffusion import StableDiffusionA1111Provider
from backend.media_engine.storage import get_media_storage
from backend.models.media_asset import MediaAsset
from backend.db.session import SessionLocal


def _parse_size(size: str) -> Tuple[int, int]:
    try:
        w, h = [int(x) for x in size.lower().split("x", 1)]
        return w, h
    except Exception:
        return 1024, 1024


def _imagen_aspect_ratio(w: int, h: int) -> str:
    if w <= 0 or h <= 0:
        return "1:1"
    r = w / h
    candidates = {
        "1:1": 1.0,
        "16:9": 16 / 9,
        "9:16": 9 / 16,
        "4:3": 4 / 3,
        "3:4": 3 / 4,
    }
    return min(candidates.items(), key=lambda kv: abs(kv[1] - r))[0]


def _imagen_image_size(w: int, h: int) -> str:
    # Imagen supports 1K and 2K (for standard/ultra). Fast may ignore/limit.
    mx = max(w, h)
    if mx >= 1500:
        return "2K"
    return "1K"


def _stability_aspect_ratio(w: int, h: int) -> str:
    if w <= 0 or h <= 0:
        return "1:1"
    r = w / h
    candidates = {
        "1:1": 1.0,
        "16:9": 16 / 9,
        "21:9": 21 / 9,
        "9:16": 9 / 16,
        "9:21": 9 / 21,
        "4:5": 4 / 5,
        "5:4": 5 / 4,
        "4:3": 4 / 3,
        "3:2": 3 / 2,
        "2:3": 2 / 3,
    }
    return min(candidates.items(), key=lambda kv: abs(kv[1] - r))[0]


class MediaGenerationEngine:
    """
    Module 4 pipeline:
    1) generate prompt
    2) generate image
    3) save image
    4) attach url back to post workflow
    """

    def __init__(self) -> None:
        self._storage = get_media_storage()

        self._renderer = PillowRenderer()

        self._openai = None
        if settings.openai_api_key:
            self._openai = OpenAIImagesProvider(api_key=settings.openai_api_key, model=settings.openai_image_model)

        self._gemini = None
        if settings.gemini_api_key:
            self._gemini = GeminiNativeImageProvider(api_key=settings.gemini_api_key, model=settings.gemini_image_model)

        self._imagen = None
        if settings.gemini_api_key:
            self._imagen = ImagenProvider(api_key=settings.gemini_api_key, model=getattr(settings, "gemini_imagen_model", "imagen-4.0-generate-001"))

        self._sd = None
        if settings.stable_diffusion_api_url:
            self._sd = StableDiffusionA1111Provider(api_url=settings.stable_diffusion_api_url)

        self._stability = None
        if getattr(settings, "stability_api_key", None):
            self._stability = StabilityV2BetaProvider(
                StabilityV2BetaConfig(
                    api_key=str(getattr(settings, "stability_api_key") or ""),
                    client_id=getattr(settings, "stability_client_id", None),
                    client_user_id=getattr(settings, "stability_client_user_id", None),
                    client_version=getattr(settings, "stability_client_version", None),
                )
            )

    def generate(self, req: MediaGenerateRequest) -> MediaAssetResponse:
        items = self.generate_many(req)
        return items[0]

    def generate_many(self, req: MediaGenerateRequest) -> list[MediaAssetResponse]:
        from backend.security.quotas import reserve_generation, generation_slot
        from backend.models.agent import Agent
        with SessionLocal() as quota_db:
            owner = quota_db.get(Agent, req.agent_id)
            if not owner:
                raise ValueError('Generation agent not found')
            owner_id = owner.user_id
        # Wave 108: validate (skill, provider config, render inputs,
        # image count) BEFORE reserving quota, like content
        # generation. Reservations count attempts because a timed-out
        # provider may still charge -- but a request that never
        # reaches a provider must not burn the daily image quota.
        prompt = self._validate_and_prepare(req)
        with generation_slot(owner_id):
            reserve_generation(owner_id, 'image', req.number_of_images)
            return self._generate_many(req, prompt=prompt)

    def _validate_and_prepare(self, req: MediaGenerateRequest) -> str:
        """Pre-quota validation; returns the skill-injected prompt."""
        num = int(getattr(req, "number_of_images", 1) or 1)
        if num < 1 or num > 4:
            raise RuntimeError("number_of_images must be between 1 and 4")
        provider = req.provider
        configured = {
            "openai": (self._openai,
                       "OpenAI image generation not configured (set OPENAI_API_KEY)."),
            "gemini": (self._gemini,
                       "Gemini image generation not configured (set GEMINI_API_KEY)."),
            "imagen": (self._imagen,
                       "Imagen not configured (set GEMINI_API_KEY)."),
            "stability": (self._stability,
                          "Stability not configured (set STABILITY_API_KEY)."),
            "stable_diffusion": (self._sd,
                                 "Stable Diffusion not configured (set STABLE_DIFFUSION_API_URL)."),
        }
        if provider in configured and not configured[provider][0]:
            raise RuntimeError(configured[provider][1])
        if provider in {"openai", "gemini", "stable_diffusion", "render"} \
                and num != 1:
            raise RuntimeError(
                f"{provider} provider supports only number_of_images=1 in this API")
        if provider == "render":
            if req.kind in {"quote_image", "twitter_style", "carousel_slide",
                            "infographic", "headline_card"} and not req.text:
                raise RuntimeError(f"{req.kind} requires text")
            if req.kind == "list_card" and not req.items:
                raise RuntimeError("list_card requires items (list of strings)")
        if provider == "stability":
            if req.stability_image_url and req.stability_image_b64:
                raise RuntimeError(
                    "Provide at most one of stability_image_url or stability_image_b64")
            if req.stability_image_b64:
                from backend.media_engine.providers.stability_v2beta import (
                    _decode_b64)
                _decode_b64(req.stability_image_b64)
        prompt = req.image_prompt or build_image_prompt(
            kind=req.kind,
            title=req.title,
            text=req.text,
            top_text=req.top_text,
            bottom_text=req.bottom_text,
        )
        if provider in configured:
            # Skill injection: a supplied image_prompt reaches an
            # image AI only with its skill. A known template id on
            # the request governs; otherwise the image family skill.
            # (build_image_prompt already injects; marker dedupes.
            # Local render providers get no prompt text at all.)
            from backend.skill_injection import inject_into_prompt

            tpl = (getattr(req, "template", None) or "").strip() or None
            # A named template must resolve its own skill (unknown
            # ids fail closed); only an unnamed request gets the
            # generic image skill.
            prompt, _block = inject_into_prompt(
                prompt,
                template_id=tpl,
                family=None if tpl else "image",
                compact=True)
        return prompt

    def _generate_many(self, req: MediaGenerateRequest,
                       prompt: str | None = None) -> list[MediaAssetResponse]:
        # 1) Prompt (validated pre-quota by generate_many; direct
        # callers get the same validation here)
        if prompt is None:
            prompt = self._validate_and_prepare(req)

        # 2) Generate bytes
        w, h = _parse_size(req.size)

        provider = req.provider
        num = int(getattr(req, "number_of_images", 1) or 1)

        png_list: list[bytes]

        if provider == "openai":
            if not self._openai:
                raise RuntimeError("OpenAI image generation not configured (set OPENAI_API_KEY).")
            if num != 1:
                raise RuntimeError("openai provider supports only number_of_images=1 in this API")
            png_list = [self._openai.generate(prompt=prompt, size=req.size)]
        elif provider == "gemini":
            if not self._gemini:
                raise RuntimeError("Gemini image generation not configured (set GEMINI_API_KEY).")
            if num != 1:
                raise RuntimeError("gemini provider supports only number_of_images=1 in this API")
            png_list = [self._gemini.generate(prompt=prompt, size=(w, h))]
        elif provider == "imagen":
            if not self._imagen:
                raise RuntimeError("Imagen not configured (set GEMINI_API_KEY).")
            model = (req.model or getattr(settings, "gemini_imagen_model", "imagen-4.0-generate-001")).strip()
            # Allow per-request model override (standard/fast/ultra).
            provider_obj = self._imagen if model == getattr(self._imagen, "_model", None) else ImagenProvider(api_key=settings.gemini_api_key or "", model=model)
            aspect_ratio = req.imagen_aspect_ratio or _imagen_aspect_ratio(w, h)
            image_size = req.imagen_image_size or _imagen_image_size(w, h)
            png_list = provider_obj.generate(
                prompt=prompt,
                sample_count=num,
                aspect_ratio=aspect_ratio,
                image_size=image_size,
                person_generation=req.imagen_person_generation,
            )
        elif provider == "stability":
            if not self._stability:
                raise RuntimeError("Stability not configured (set STABILITY_API_KEY).")

            svc = (req.stability_service or getattr(settings, "stability_default_service", "core")).strip().lower()
            init_image = resolve_optional_image(
                image_url=req.stability_image_url,
                image_b64=req.stability_image_b64,
                mime_type=req.stability_image_mime_type,
            )

            aspect_ratio = req.stability_aspect_ratio or _stability_aspect_ratio(w, h)
            output_format = req.stability_output_format or getattr(settings, "stability_output_format", None)
            style_preset = req.stability_style_preset
            mode = req.stability_mode or getattr(settings, "stability_sd3_mode", None)
            sd3_model = req.stability_sd3_model or getattr(settings, "stability_sd3_model", None)

            # Stability services return a single image per request; generate multiple sequentially if requested.
            png_list = []
            base_seed = req.stability_seed
            for i in range(num):
                seed_i = None
                if base_seed is not None and int(base_seed) != 0:
                    seed_i = int(base_seed) + i
                png_list.append(
                    self._stability.generate(
                        service=svc,
                        prompt=prompt,
                        negative_prompt=req.stability_negative_prompt,
                        aspect_ratio=aspect_ratio,
                        seed=seed_i if seed_i is not None else (int(base_seed) if base_seed is not None else None),
                        output_format=output_format,
                        style_preset=style_preset,
                        init_image=init_image,
                        strength=req.stability_strength,
                        mode=mode,
                        sd3_model=sd3_model,
                        cfg_scale=req.stability_cfg_scale,
                    )
                )
        elif provider == "stable_diffusion":
            if not self._sd:
                raise RuntimeError("Stable Diffusion not configured (set STABLE_DIFFUSION_API_URL).")
            if num != 1:
                raise RuntimeError("stable_diffusion provider supports only number_of_images=1 in this API")
            png_list = [self._sd.txt2img(prompt=prompt, size=req.size)]
        else:
            # Render locally using Pillow.
            if num != 1:
                raise RuntimeError("render provider supports only number_of_images=1 in this API")
            if req.kind == "quote_image":
                if not req.text:
                    raise RuntimeError("quote_image requires text")
                tpl = (req.template or "").strip() or None
                if not tpl:
                    try:
                        from backend.models.agent import Agent
                        from backend.media_engine.template_policy import pick_quote_template

                        db2 = SessionLocal()
                        try:
                            agent = db2.get(Agent, int(req.agent_id))
                            # Explicit picker selections win. Phase-2 ids
                            # are not in the legacy mix; without this, an
                            # all-zero legacy mix meant "random legacy".
                            from backend.media_engine.providers.phase2_templates import TEMPLATES as PHASE2_TEMPLATES
                            from backend.orchestrator.adapt import TEMPLATE_FORMS
                            preferred = [str(t) for t in (getattr(agent, "preferred_templates", None) or [])] if agent else []
                            phase2 = [t for t in preferred if t in PHASE2_TEMPLATES and TEMPLATE_FORMS.get(t) == "quote_image"]
                            if phase2:
                                import hashlib
                                tpl = phase2[int(hashlib.sha256(req.text.encode()).hexdigest(), 16) % len(phase2)]
                            else:
                                tpl = pick_quote_template((getattr(agent, "quote_template_mix", None) or {}) if agent else {})
                        finally:
                            db2.close()
                    except Exception:
                        tpl = "quote_8_black_center"

                from backend.media_engine.providers.phase2_templates import TEMPLATES as _PHASE2_TEMPLATES
                if tpl in _PHASE2_TEMPLATES:
                    from backend.media_engine.providers.phase2_templates import render_template as _render_phase2
                    _result = _render_phase2(tpl, text=req.text, display_name=req.display_name or req.title or "Influencer", handle=req.handle or "@influencer")
                    png_list = [_result.png_bytes]
                    prompt = prompt or _result.prompt_used
                # Allow twitter-style quote cards to be selected from the quote template list.
                # (These are rendered by the twitter_style renderer, not the quote renderer.)
                elif tpl in {"twitter_light", "twitter_dark"}:
                    tweet_text = str(req.text or "").strip()
                    attrib = str(req.attribution or "").strip()
                    if attrib:
                        tweet_text = (tweet_text + "\n\n— " + attrib).strip()

                    result = self._renderer.render_twitter_style(
                        text=tweet_text,
                        title=req.title,
                        display_name=req.display_name or req.title,
                        handle=req.handle,
                        verified=req.verified,
                        template=tpl,
                        timestamp_text=req.timestamp_text,
                        size=(w, h),
                    )
                    png_list = [result.png_bytes]
                    prompt = prompt or result.prompt_used
                else:
                    bg_img = None
                    try:
                        from backend.media_engine.quote_templates import PHOTO_TEMPLATES

                        if tpl in PHOTO_TEMPLATES:
                            bg_prompt = (req.image_prompt or "").strip()
                            if not bg_prompt:
                                # Avoid using the default quote_image prompt (it mentions typography).
                                bg_prompt = f"cinematic moody background photo, theme: {str(req.text or '').strip()}"
                            if bg_prompt:
                                bg_prompt = bg_prompt + ". No text, no letters, no watermark."
                                # Skill injection: quote background art
                                # is governed by the quote skill.
                                from backend.skill_injection import inject_into_prompt as _inject

                                bg_prompt, _bg_block = _inject(
                                    bg_prompt, template_id=tpl, compact=True)

                                bg_bytes = None
                                if self._stability:
                                    aspect = _stability_aspect_ratio(w, h)
                                    bg_bytes = self._stability.generate(
                                        service="core",
                                        prompt=bg_prompt,
                                        aspect_ratio=aspect,
                                        output_format="png",
                                    )
                                elif self._imagen:
                                    images = self._imagen.generate(
                                        prompt=bg_prompt,
                                        sample_count=1,
                                        aspect_ratio=_imagen_aspect_ratio(w, h),
                                        image_size=_imagen_image_size(w, h),
                                        person_generation=req.imagen_person_generation,
                                    )
                                    bg_bytes = images[0] if images else None
                                elif self._gemini:
                                    bg_bytes = self._gemini.generate(prompt=bg_prompt, size=(w, h))
                                elif self._openai:
                                    bg_bytes = self._openai.generate(prompt=bg_prompt, size=req.size)
                                elif self._sd:
                                    bg_bytes = self._sd.txt2img(prompt=bg_prompt, size=req.size)

                                if bg_bytes:
                                    bg_img = Image.open(io.BytesIO(bg_bytes)).convert("RGB")
                    except Exception:
                        bg_img = None

                    result = self._renderer.render_quote_image(
                        text=req.text,
                        attribution=req.attribution,
                        size=(w, h),
                        template=tpl,
                        background=bg_img,
                    )
                    png_list = [result.png_bytes]
                    prompt = prompt or result.prompt_used
            elif req.kind == "twitter_style":
                if not req.text:
                    raise RuntimeError("twitter_style requires text")
                # Story snapshot styles now include the phase2 story-form
                # templates (picker, 2026-12-14): render those through the
                # template registry; legacy card styles keep the twitter
                # renderer. Existing agents are unaffected.
                from backend.media_engine.providers.phase2_templates import (
                    TEMPLATES as _PHASE2_TEMPLATES,
                    render_template as _render_phase2,
                )

                if (req.template or "") in _PHASE2_TEMPLATES and (
                    _PHASE2_TEMPLATES[req.template].get("form") == "story"
                ):
                    result = _render_phase2(
                        req.template,
                        text=req.text,
                        display_name=req.display_name or req.title or "Influencer",
                        handle=req.handle or "@influencer",
                    )
                else:
                    result = self._renderer.render_twitter_style(
                        text=req.text,
                        title=req.title,
                        display_name=req.display_name,
                        handle=req.handle,
                        verified=req.verified,
                        template=req.template,
                        timestamp_text=req.timestamp_text,
                        size=(w, h),
                    )
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            elif req.kind == "carousel_slide":
                if not req.text:
                    raise RuntimeError("carousel_slide requires text")
                result = self._renderer.render_carousel_slide(title=req.title, text=req.text, size=(w, h))
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            elif req.kind == "infographic":
                if not req.text:
                    raise RuntimeError("infographic requires text")
                result = self._renderer.render_infographic(title=req.title, text=req.text, size=(w, h))
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            elif req.kind == "meme":
                result = self._renderer.render_meme(
                    top_text=req.top_text,
                    bottom_text=req.bottom_text,
                    text=req.text,
                    size=(w, h),
                )
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            elif req.kind == "headline_card":
                # Phase 2 Pillow template: big serif headline + kicker.
                if not req.text:
                    raise RuntimeError("headline_card requires text")
                result = self._renderer.render_headline_card(
                    title=req.title,
                    text=req.text,
                    size=(w, h),
                    kicker=req.title,
                )
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            elif req.kind == "list_card":
                # Phase 2 Pillow template: numbered tips list.
                if not req.items:
                    raise RuntimeError("list_card requires items (list of strings)")
                result = self._renderer.render_list_card(
                    title=req.title,
                    items=req.items,
                    size=(w, h),
                )
                png_list = [result.png_bytes]
                prompt = prompt or result.prompt_used
            else:
                # meme/infographic fallback: render a twitter-style text image
                fallback_text = req.text or "Placeholder"
                result = self._renderer.render_twitter_style(text=fallback_text, title=req.kind, size=(w, h))
                png_list = [result.png_bytes]

        # 3) Save image(s). Use db id to ensure unique key.
        # Wave 108: encode/validate every image before inserting any
        # row (non-image provider bytes used to raise PIL's
        # UnidentifiedImageError as a 500 after committing an asset),
        # and roll the whole batch back on a storage failure instead
        # of leaving orphan assets with no URL / earlier assets the
        # caller never got a response for.
        encoded_list: list[bytes] = []
        for png_bytes in png_list:
            # Providers may return JPEG/WebP regardless of the requested format.
            # Persist the PNG encoding promised by this API and storage key.
            try:
                with Image.open(io.BytesIO(png_bytes)) as generated:
                    if generated.width * generated.height > 16777216:
                        raise RuntimeError("Generated image exceeds the pixel limit")
                    encoded = io.BytesIO()
                    generated.save(encoded, format="PNG")
                    encoded_list.append(encoded.getvalue())
            except RuntimeError:
                raise
            except Exception:
                raise RuntimeError(
                    "Image provider returned data that is not a valid image") from None
        db = SessionLocal()
        created: list[tuple[int, str]] = []  # (asset_id, storage key)
        try:
            responses: list[MediaAssetResponse] = []
            for png_bytes in encoded_list:
                asset = MediaAsset(agent_id=req.agent_id, kind=req.kind, provider=provider, prompt=prompt, storage_url=None)
                db.add(asset)
                db.commit()
                db.refresh(asset)
                key = f"agent_{req.agent_id}/{req.kind}/{asset.id}.png"
                created.append((asset.id, key))
                url = self._storage.put_png(key=key, png_bytes=png_bytes)
                asset.storage_url = url
                db.commit()
                b64_png = base64.b64encode(png_bytes).decode("ascii") if req.return_b64 else None
                responses.append(
                    MediaAssetResponse(
                        asset_id=asset.id,
                        agent_id=req.agent_id,
                        kind=req.kind,
                        provider=provider,
                        prompt=prompt,
                        url=url,
                        b64_png=b64_png,
                    )
                )
            return responses
        except Exception:
            db.rollback()
            for asset_id, key in created:
                try:
                    self._storage.delete(key=key)
                except Exception:
                    pass
                try:
                    row = db.get(MediaAsset, asset_id)
                    if row is not None:
                        db.delete(row)
                    db.commit()
                except Exception:
                    db.rollback()
            raise
        finally:
            db.close()
