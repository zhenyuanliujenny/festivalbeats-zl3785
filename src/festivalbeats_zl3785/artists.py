"""Search and summarize published lineup entries without merging identities."""

import re

import pandas as pd


def normalize_artist_name(name):
    """Normalize an artist name for searching, not identity matching.

    Parameters
    ----------
    name : str
        Published artist name.

    Returns
    -------
    str
        Case-folded name with surrounding and repeated whitespace removed.
        B2B, b 2 b, and b-2-b become b2b. Other punctuation and accents remain.
        The original name is not modified and a B2B act is not split.

    Examples
    --------
    >>> normalize_artist_name("  Artist A  B 2 B  Artist B ")
    'artist a b2b artist b'
    """
    if not isinstance(name, str):
        raise ValueError("name must be a string.")
    name = name.casefold()
    name = re.sub(r"\bb[\s-]*2[\s-]*b\b", "b2b", name)
    return re.sub(r"\s+", " ", name).strip()


def _validate_lineup(lineup):
    if not isinstance(lineup, pd.DataFrame):
        raise ValueError("lineup must be a pandas DataFrame.")
    required = ["festival_id", "artist_id", "artist_name"]
    if not all(column in lineup.columns for column in required):
        raise ValueError("lineup must contain festival_id, artist_id, and artist_name.")
    if lineup[required].isna().any().any():
        raise ValueError("Festival IDs, artist IDs, and artist names must not be missing.")
    if not lineup["artist_name"].map(lambda name: isinstance(name, str) and bool(name.strip())).all():
        raise ValueError("Artist names must be nonempty strings.")


def search_artist(lineup, name, exact=False):
    """Find artist-name matches within an already collected lineup table.

    Parameters
    ----------
    lineup : pandas.DataFrame
        The lineup table returned by get_lineups.
    name : str
        Nonempty search text. Matching ignores case, repeated whitespace,
        and the supported B2B spelling differences.
    exact : bool
        Match the entire normalized name if True. Otherwise use a literal
        substring, not a regular expression. Default False.

    Returns
    -------
    pandas.DataFrame
        Matching input rows with an additional artist_name_normalized column.
        Original names, artist IDs, and edition IDs are preserved. Different
        IDs with the same name remain separate. No API requests are made.

    Examples
    --------
    >>> from festivalbeats_zl3785 import get_lineups
    >>> batch = get_lineups(["parookaville-2026"])  # doctest: +SKIP
    >>> search_artist(batch["lineup"], "Charlotte de Witte")  # doctest: +SKIP
    """
    _validate_lineup(lineup)
    query = normalize_artist_name(name)
    if not query:
        raise ValueError("Search text must not be empty.")
    if not isinstance(exact, bool):
        raise ValueError("exact must be True or False.")
    result = lineup.copy(deep=True)
    result["artist_name_normalized"] = result["artist_name"].map(normalize_artist_name).astype("string")
    if exact:
        matches = result["artist_name_normalized"] == query
    else:
        matches = result["artist_name_normalized"].str.contains(query, regex=False, na=False)
    return result.loc[matches].reset_index(drop=True)


def count_artist_appearances(lineup):
    """Count distinct festival editions listing each artist ID in a sample.

    Parameters
    ----------
    lineup : pandas.DataFrame
        A collected lineup table containing festival_id, artist_id, and
        artist_name. Duplicate edition and artist pairs count only once.

    Returns
    -------
    pandas.DataFrame
        artist_id, artist_name, and festival_count, sorted by descending
        count and then name. artist_name is the first published name for
        that ID in the input. Name variants sharing an ID count together;
        identical names with different IDs stay separate.

    Notes
    -----
    Counts describe published listings in the supplied sample, not confirmed
    performances or popularity. Check the batch outcomes for missing editions.
    B2B acts remain separate identities. No network requests are made.

    Examples
    --------
    >>> sample = pd.DataFrame({"festival_id": [1, 1, 2],
    ...                        "artist_id": [10, 10, 10],
    ...                        "artist_name": ["Artist A"] * 3})
    >>> count_artist_appearances(sample)["festival_count"].tolist()
    [2]
    """
    _validate_lineup(lineup)
    if lineup.empty:
        return pd.DataFrame({"artist_id": pd.Series(dtype="int64"),
                             "artist_name": pd.Series(dtype="string"),
                             "festival_count": pd.Series(dtype="int64")})
    result = (
        lineup.groupby("artist_id", as_index=False, sort=False)
        .agg(artist_name=("artist_name", "first"), festival_count=("festival_id", "nunique"))
        .sort_values(["festival_count", "artist_name", "artist_id"], ascending=[False, True, True])
        .reset_index(drop=True)
    )
    return result
