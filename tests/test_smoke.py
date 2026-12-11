from aml import config


def test_config_paths_inside_repo():
    assert config.DB_PATH.is_relative_to(config.ROOT)
    assert config.MEMORY_LIMIT == "1GB"
