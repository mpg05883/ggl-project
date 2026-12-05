"""Entry-point stub: prints the resolved config.

Replace the body with real training code. Instantiate pieces from the
config with `hydra.utils.instantiate`, for example:

    model = instantiate(cfg.model.net)
    trainer = instantiate(
        cfg.trainer, callbacks=list(instantiate(cfg.callbacks).values())
    )
"""

import hydra
from omegaconf import DictConfig, OmegaConf


@hydra.main(version_base=None, config_path="conf", config_name="config")
def main(cfg: DictConfig) -> None:
    print(OmegaConf.to_yaml(cfg, resolve=True))


if __name__ == "__main__":
    main()
