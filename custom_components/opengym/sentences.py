from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

SOURCE_DIR = Path(__file__).parent / "sentences"
LANGUAGES = ("de", "en")
FILE_NAME = "opengym.yaml"
MARKER = "# managed-by: opengym"


def _variants() -> dict[str, str]:
    out = {lang: lang for lang in LANGUAGES}
    try:
        from home_assistant_intents import get_languages

        for variant in get_languages():
            base = variant.split("-")[0].split("_")[0]
            if base in LANGUAGES:
                out.setdefault(variant, base)
    except Exception:  # noqa: BLE001
        pass
    return out


def _install(config_dir: Path) -> list[str]:
    changed = []
    for folder, lang in _variants().items():
        source = SOURCE_DIR / f"{lang}.yaml"
        if not source.exists():
            continue
        text = source.read_text("utf-8").replace(f'language: "{lang}"', f'language: "{folder}"', 1)
        content = f"{MARKER} (delete this line to keep your own edits)\n" + text
        target = config_dir / "custom_sentences" / folder / FILE_NAME
        if target.exists():
            current = target.read_text("utf-8")
            if not current.startswith(MARKER) or current == content:
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, "utf-8")
        changed.append(folder)
    return changed


def _remove(config_dir: Path) -> list[str]:
    removed = []
    for folder in _variants():
        target = config_dir / "custom_sentences" / folder / FILE_NAME
        if target.exists() and target.read_text("utf-8").startswith(MARKER):
            target.unlink()
            removed.append(folder)
    return removed


async def async_install_sentences(hass: HomeAssistant) -> None:
    try:
        changed = await hass.async_add_executor_job(_install, Path(hass.config.config_dir))
    except OSError as err:
        _LOGGER.warning("openGym: could not install Assist sentences (%s)", err)
        return
    if changed and hass.services.has_service("conversation", "reload"):
        for lang in changed:
            await hass.services.async_call("conversation", "reload", {"language": lang}, blocking=False)
        _LOGGER.info("openGym: Assist sentences installed (%s)", ", ".join(changed))


async def async_remove_sentences(hass: HomeAssistant) -> None:
    try:
        removed = await hass.async_add_executor_job(_remove, Path(hass.config.config_dir))
    except OSError as err:  # pragma: no cover
        _LOGGER.debug("openGym: could not remove Assist sentences (%s)", err)
        return
    if removed and hass.services.has_service("conversation", "reload"):
        for lang in removed:
            await hass.services.async_call("conversation", "reload", {"language": lang}, blocking=False)
