import pytest

import run

CONFIGS = ["default", "ocr-full", "table-accurate", "enrich", "vlm"]


@pytest.mark.parametrize("config", CONFIGS)
def test_every_config_builds_a_converter(config):
    assert run.build_converter(config) is not None


def test_unknown_config_is_rejected():
    with pytest.raises(ValueError):
        run.pipeline_options("does-not-exist")
