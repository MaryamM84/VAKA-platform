"""Reusable write-only application of the configured DRF throttle scope."""


class WriteScopedThrottleMixin:
    """Apply the view's configured DRF scopes only to write requests.

    This avoids throttling read-only GET requests on collection endpoints that
    also support POST, while keeping DRF's standard Retry-After behaviour.
    """

    throttle_methods = frozenset({"POST", "PUT", "PATCH", "DELETE"})

    def get_throttles(self):
        if self.request.method not in self.throttle_methods:
            return []
        return super().get_throttles()
