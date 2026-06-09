"""Shared query filter helpers for API routers."""


def arn_filter(arn: str, column: str = "broker_code") -> tuple[str, list]:
    """Return SQL fragment and params for ARN (broker_code) filtering."""
    if arn == "ALL":
        return "", []
    return f"AND {column} = ?", [arn]


def registrar_filter(registrar: str, column: str = "registrar") -> tuple[str, list]:
    """Return SQL fragment and params for registrar filtering."""
    if registrar == "ALL":
        return "", []
    return f"AND {column} = ?", [registrar]


def append_filters(base_filters: list, base_params: list, *clauses: tuple[str, list]) -> tuple[list, list]:
    """Merge multiple filter clauses into filter list and params."""
    filters, params = list(base_filters), list(base_params)
    for clause, clause_params in clauses:
        if clause:
            # clause is like "AND col = ?" — strip leading AND for WHERE building
            filters.append(clause.removeprefix("AND ").strip())
            params.extend(clause_params)
    return filters, params
