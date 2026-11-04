import pytest
from mediguard_api.db import database_engine


@pytest.mark.parametrize("url", ["sqlite:///:memory:", "not-a-database-url"])
def test_unsupported_database_configuration_fails_without_echoing_url(url: str) -> None:
    with pytest.raises(ValueError) as error:
        database_engine(url)
    assert url not in str(error.value)
