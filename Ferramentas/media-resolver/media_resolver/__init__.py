"""Local editorial media resolver. No credentials are returned by the public API."""
__version__ = "0.1.0"


def get_clip(title, season, episode, start, end, project_assets, **options):
    from .service import Resolver
    config_path = options.pop("config_path", None)
    return Resolver(config_path).get_clip(title, season, episode, start, end,
                                          project_assets, **options)
