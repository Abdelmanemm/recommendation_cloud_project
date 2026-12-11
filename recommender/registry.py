"""The list of models the trainer builds and the API serves (NBD-53, B3).

To add a model (for example the hybrid H1), add one line to MODELS. The name is
the key the API uses to ask for the model. `fit_inputs` lists the extra tables the
model's fit() takes as keyword arguments, next to the ratings:

    model.fit(ratings, items=items)   # fit_inputs=("items",)
    model.fit(ratings, users=users)   # fit_inputs=("users",)

A model whose code is not in the repository yet (its pull request is not merged)
is skipped by the trainer with a message. Nothing breaks.
"""

import importlib
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelSpec:
    name: str            # key used by the trainer, the saved file and the API
    target: str          # "package.module:ClassName"
    task: str            # Linear issue that owns the model
    fit_inputs: tuple = ()   # extra tables passed to fit(): "items", "users"
    kwargs: dict = field(default_factory=dict)  # constructor settings


MODELS = [
    ModelSpec("popular", "recommender.baselines:PopularityBaseline", "NBD-46"),
    ModelSpec("demographic", "recommender.demographic:DemographicRecommender", "NBD-47", ("users",)),
    ModelSpec("knowledge", "recommender.knowledge_based:KnowledgeBasedRecommender", "NBD-43", ("items",)),
    ModelSpec("content", "recommender.content_based:ContentBasedRecommender", "NBD-48", ("items",)),
    ModelSpec("collaborative",
              "recommender.collaborative_filtering:CollaborativeFilteringRecommender", "NBD-49"),
    ModelSpec("mf", "recommender.matrix_factorization:M5", "NBD-50"),
]

TABLES = ("ratings", "items", "users")


class ModelNotAvailable(Exception):
    """The model's code is not in the repository (yet)."""


def get_spec(name, models=None):
    for spec in models if models is not None else MODELS:
        if spec.name == name:
            return spec
    known = ", ".join(s.name for s in (models if models is not None else MODELS))
    raise KeyError(f"unknown model {name!r} (known models: {known})")


def model_class(spec):
    """Import the model class. Raises ModelNotAvailable if its module is missing."""
    module_name, class_name = spec.target.split(":")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        # Only "the model's own module is missing" means not available. A missing
        # package inside the model's code is a real error and is raised as is.
        if error.name and module_name.startswith(error.name):
            raise ModelNotAvailable(f"{module_name} is not in the repository yet") from error
        raise
    try:
        return getattr(module, class_name)
    except AttributeError as error:
        raise ModelNotAvailable(f"{spec.target} does not exist") from error


def build(spec):
    """A new, untrained instance of the model."""
    return model_class(spec)(**spec.kwargs)


def fit(spec, model, tables):
    """Train `model` on the tables {"ratings": ..., "items": ..., "users": ...}."""
    extra = {name: tables[name] for name in spec.fit_inputs}
    model.fit(tables["ratings"], **extra)
    return model
