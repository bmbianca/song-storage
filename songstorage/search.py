"""Search criteria parsing and filtering engine for SongStorage."""

import re
from dataclasses import dataclass
from pathlib import Path

from songstorage.database import SongRecord, get_all_songs, init_db
from songstorage.logger import get_logger
from songstorage.validators import (
    ValidationError,
    validate_release_date,
    validate_song_id,
)

logger = get_logger(__name__)

SEARCHABLE_FIELDS = frozenset(
    {"id", "filename", "artist", "title", "release_date", "tags", "format"}
)
ORDERABLE_FIELDS = frozenset({"id", "release_date"})

_CONTAIN_PATTERN = re.compile(
    r"^([a-zA-Z_]+)\s+contains?\s+(.+)$",
    flags=re.IGNORECASE,
)
_OPERATOR_PATTERN = re.compile(
    r"^([a-zA-Z_]+)\s*(!=|>=|<=|>|<|=)\s*(.+)$"
)
_INLINE_AND_SPLIT_PATTERN = re.compile(
    r"\s+AND\s+"
    r"|\s+[aA][nN][dD]\s+"
    r"(?=[a-zA-Z_]+\s*(?:!=|>=|<=|>|<|=|[cC][oO][nN][tT][aA][iI][nN][sS]?\s))"
)


@dataclass(frozen=True)
class SearchRule:
    """Represents a single validated search filter condition.

    Attributes:
        field: Database column name to inspect.
        operator: Normalized comparison operator (``=``, ``!=``, ``<``,
            ``<=``, ``>``, ``>=``, or ``contain``).
        value: Normalized target value for the comparison.
    """

    field: str
    operator: str
    value: str


def _strip_wrapping_quotes(value: str) -> str:
    """Remove matching single or double quotes wrapping a rule value.

    Args:
        value: Raw value string extracted from a search expression.

    Returns:
        The unwrapped, whitespace-stripped value.
    """
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "'\"":
        return cleaned[1:-1].strip()
    return cleaned


def parse_rule(rule_text: str) -> SearchRule:
    """Parse and validate a single search rule expression.

    Supports ``field=value``, ``field!=value``, ``field<value``,
    ``field<=value``, ``field>value``, ``field>=value``, and
    ``field contain value`` (or ``field contains value``).

    Args:
        rule_text: Single filter rule string.

    Returns:
        A validated SearchRule instance.

    Raises:
        ValidationError: If the rule syntax, field name, operator, or
            value is invalid.
    """
    cleaned = rule_text.strip()
    if not cleaned:
        raise ValidationError("Search rule cannot be empty.")

    contain_match = _CONTAIN_PATTERN.match(cleaned)
    operator_match = _OPERATOR_PATTERN.match(cleaned)

    if contain_match:
        raw_field, raw_value = contain_match.groups()
        operator = "contain"
    elif operator_match:
        raw_field, operator, raw_value = operator_match.groups()
    else:
        raise ValidationError(
            f"Invalid search rule '{rule_text}'. Expected 'field=value' "
            "or 'field contain value'."
        )

    field = raw_field.lower()
    if field not in SEARCHABLE_FIELDS:
        valid_fields = ", ".join(sorted(SEARCHABLE_FIELDS))
        raise ValidationError(
            f"Unknown search field '{raw_field}'. "
            f"Valid fields: {valid_fields}"
        )

    if operator in {"<", "<=", ">", ">="} and field not in ORDERABLE_FIELDS:
        raise ValidationError(
            f"Operator '{operator}' is only supported for "
            f"{', '.join(sorted(ORDERABLE_FIELDS))}."
        )

    if operator == "contain" and field == "id":
        raise ValidationError("Operator 'contain' is not supported for 'id'.")

    value = _strip_wrapping_quotes(raw_value)
    if not value:
        raise ValidationError(
            f"Search value for field '{field}' cannot be empty."
        )

    if field == "id":
        try:
            numeric_id = int(value)
        except ValueError as exc:
            raise ValidationError(
                f"Invalid song ID '{value}'. Expected a positive integer."
            ) from exc
        value = str(validate_song_id(numeric_id))
    elif field == "release_date":
        validated_date = validate_release_date(value)
        value = validated_date or ""
    elif field == "format":
        value = value.lstrip(".").casefold()
        if not value:
            raise ValidationError("Format filter cannot be empty.")
    else:
        value = value.casefold()

    return SearchRule(field=field, operator=operator, value=value)


def parse_criteria(raw_criteria: list[str]) -> list[SearchRule]:
    """Parse one or more CLI search arguments into SearchRule objects.

    Multiple arguments are combined with logical AND. Standalone ``AND``
    tokens (case-insensitive) and inline ``AND`` conjunctions between
    rules (e.g., ``"artist=Queen AND format=mp3"``) are split into
    individual rules while preserving ``and`` inside song or artist
    values.

    Args:
        raw_criteria: Raw criteria strings supplied via the CLI.

    Returns:
        A non-empty list of validated SearchRule objects.

    Raises:
        ValidationError: If no criteria are provided or ``AND`` is
            misplaced.
    """
    if not raw_criteria:
        raise ValidationError("At least one search criterion is required.")

    rule_strings: list[str] = []
    expect_rule = True

    for token in raw_criteria:
        stripped = token.strip()
        if not stripped:
            raise ValidationError("Search criterion cannot be empty.")

        if stripped.upper() == "AND":
            if expect_rule:
                raise ValidationError(
                    "Misplaced 'AND' operator in search criteria."
                )
            expect_rule = True
            continue

        if stripped.startswith("AND ") or stripped.endswith(" AND"):
            raise ValidationError(
                f"Misplaced 'AND' operator in '{stripped}'."
            )

        parts = _INLINE_AND_SPLIT_PATTERN.split(stripped)
        for part in parts:
            if not part.strip():
                raise ValidationError(
                    f"Empty rule around 'AND' in '{stripped}'."
                )
            rule_strings.append(part.strip())

        expect_rule = False

    if expect_rule or not rule_strings:
        raise ValidationError("Search criteria cannot end with 'AND'.")

    return [parse_rule(rule_text) for rule_text in rule_strings]


def matches_rule(song: SongRecord, rule: SearchRule) -> bool:
    """Evaluate whether a single song record satisfies a SearchRule.

    Args:
        song: Song metadata dictionary fetched from the database.
        rule: Validated SearchRule to evaluate.

    Returns:
        True if the song satisfies the rule, False otherwise.
    """
    raw_field_value = song.get(rule.field)

    if rule.field == "tags":
        song_tags = (
            {
                tag.strip().casefold()
                for tag in str(raw_field_value).split(",")
                if tag.strip()
            }
            if raw_field_value
            else set()
        )
        if rule.operator in {"contain", "="}:
            return rule.value in song_tags
        if rule.operator == "!=":
            return rule.value not in song_tags
        return False

    if raw_field_value is None:
        return rule.operator == "!="

    if rule.field == "id":
        left_id = int(raw_field_value)
        right_id = int(rule.value)
        return _compare_values(left_id, right_id, rule.operator)

    left_text = str(raw_field_value).casefold()
    if rule.operator == "contain":
        return rule.value in left_text

    return _compare_values(left_text, rule.value, rule.operator)


def _compare_values(
    left: int | str,
    right: int | str,
    operator: str,
) -> bool:
    """Compare two homogeneous values with a comparison operator.

    Args:
        left: Value from the song record.
        right: Target value from the search rule.
        operator: One of ``=``, ``!=``, ``<``, ``<=``, ``>``, ``>=``.

    Returns:
        Boolean result of the comparison.
    """
    if operator == "=":
        return left == right
    if operator == "!=":
        return left != right
    if operator == "<":
        return left < right
    if operator == "<=":
        return left <= right
    if operator == ">":
        return left > right
    if operator == ">=":
        return left >= right
    return False


def search_songs(
    db_path: Path,
    raw_criteria: list[str],
) -> list[SongRecord]:
    """Search the database for songs matching all criteria (AND).

    Args:
        db_path: Path to the SQLite database file.
        raw_criteria: List of raw search criterion strings from the CLI.

    Returns:
        A list of matching song metadata dictionaries ordered by ID.
    """
    rules = parse_criteria(raw_criteria)
    init_db(db_path)

    all_songs = get_all_songs(db_path)
    matches = [
        song
        for song in all_songs
        if all(matches_rule(song, rule) for rule in rules)
    ]

    formatted_rules = " AND ".join(
        f"{rule.field} {rule.operator} {rule.value}" for rule in rules
    )
    logger.info(
        "Search [%s] returned %d match(es)",
        formatted_rules,
        len(matches),
    )
    return matches
