from rest_framework import serializers


def query_text(params, name):
    """Trim optional search text and reject characters unsupported by the database."""
    try:
        return serializers.CharField(allow_blank=True).run_validation(params.get(name, ""))
    except serializers.ValidationError as exc:
        raise serializers.ValidationError({name: exc.detail}) from exc
