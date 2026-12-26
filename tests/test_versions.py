import json
from pathlib import Path

import ha_eos

ADDON = Path(__file__).parent.parent / "ha_eos"


def test_add_on_app_and_integration_carry_one_version():
    config = (ADDON / "config.yaml").read_text("utf-8")
    manifest = json.loads((ADDON / "custom_components" / "ha_eos" / "manifest.json").read_text("utf-8"))
    assert f'version: "{ha_eos.__version__}"' in config
    assert manifest["version"] == ha_eos.__version__
    assert f"## {ha_eos.__version__}" in (ADDON / "CHANGELOG.md").read_text("utf-8")


def test_both_languages_have_the_same_texts():
    def keys(node, path=""):
        if not isinstance(node, dict):
            return {path}
        return set().union(*(keys(value, f"{path}/{key}") for key, value in node.items()))

    for folder in (ADDON / "app" / "ha_eos" / "translations",
                   ADDON / "custom_components" / "ha_eos" / "translations"):
        german, english = (json.loads((folder / f"{lang}.json").read_text("utf-8"))
                           for lang in ("de", "en"))
        assert keys(german) == keys(english), folder
    integration = ADDON / "custom_components" / "ha_eos"
    assert json.loads((integration / "strings.json").read_text("utf-8")) == json.loads(
        (integration / "translations" / "en.json").read_text("utf-8"))
