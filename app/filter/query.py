from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import String, and_, cast, or_

from app.models import MasterContact


FIELDS = {
    column.name: getattr(MasterContact, MasterContact.__mapper__.get_property_by_column(column).key)
    for column in MasterContact.__table__.columns
    if column.name != "id"
}
FIELDS["id"] = MasterContact.id

TEXT_OPERATORS = {"equals", "not_equals", "contains", "starts_with", "in_list", "is_empty", "is_not_empty"}
ORDER_OPERATORS = {"greater_than", "less_than", "range"}


class FilterValidationError(ValueError):
    pass


def _coerce(column, value):
    if value is None:
        return None
    python_type = column.property.columns[0].type.python_type
    if python_type is date:
        return date.fromisoformat(str(value))
    if python_type is datetime:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if python_type is int:
        return int(value)
    if python_type is Decimal:
        return Decimal(str(value))
    if hasattr(python_type, "__members__"):
        return python_type[str(value).upper()]
    return str(value)


def build_predicate(spec):
    filters = spec.get("filters", [])
    if not isinstance(filters, list) or len(filters) > 30:
        raise FilterValidationError("filters must be a list containing at most 30 rules")
    clauses = []
    try:
        for rule in filters:
            field = rule.get("field")
            operator = rule.get("operator", "equals")
            if field not in FIELDS:
                raise FilterValidationError(f"Unknown filter field: {field}")
            column = FIELDS[field]
            if operator == "equals":
                clause = column == _coerce(column, rule.get("value"))
            elif operator == "not_equals":
                clause = column != _coerce(column, rule.get("value"))
            elif operator == "contains":
                clause = cast(column, String).ilike(f"%{str(rule.get('value', ''))}%")
            elif operator == "starts_with":
                clause = cast(column, String).ilike(f"{str(rule.get('value', ''))}%")
            elif operator == "in_list":
                values = rule.get("value", [])
                if isinstance(values, str):
                    values = [item.strip() for item in values.split(",") if item.strip()]
                clause = column.in_([_coerce(column, item) for item in values])
            elif operator == "greater_than":
                clause = column > _coerce(column, rule.get("value"))
            elif operator == "less_than":
                clause = column < _coerce(column, rule.get("value"))
            elif operator == "range":
                clause = column.between(_coerce(column, rule.get("value")), _coerce(column, rule.get("value_to")))
            elif operator == "is_empty":
                clause = or_(column.is_(None), column == "") if column.property.columns[0].type.python_type is str else column.is_(None)
            elif operator == "is_not_empty":
                clause = and_(column.is_not(None), column != "") if column.property.columns[0].type.python_type is str else column.is_not(None)
            else:
                raise FilterValidationError(f"Unsupported operator: {operator}")
            clauses.append(clause)
    except (TypeError, ValueError, KeyError) as exc:
        if isinstance(exc, FilterValidationError):
            raise
        raise FilterValidationError(f"Invalid filter value: {exc}") from exc
    if not clauses:
        return None
    return (or_ if str(spec.get("logic", "AND")).upper() == "OR" else and_)(*clauses)


def serialize_contact(contact):
    result = {}
    for column in MasterContact.__table__.columns:
        attribute = MasterContact.__mapper__.get_property_by_column(column).key
        value = getattr(contact, attribute)
        if hasattr(value, "value"):
            value = value.value
        elif isinstance(value, (date, datetime)):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = str(value)
        result[column.name] = value
    return result


def filter_metadata():
    return [{"name": name, "type": column.property.columns[0].type.python_type.__name__} for name, column in FIELDS.items()]
