"""Shared, testable clean/transform/enrich pipeline."""

from .transform import TransformResult, transform_chunk

__all__ = ["TransformResult", "transform_chunk"]
