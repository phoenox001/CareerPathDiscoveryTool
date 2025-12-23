"""
O*NET occupation matching using fuzzy matching and tag-based search.

This module matches normalized career titles to O*NET occupations using
exact matching, fuzzy string matching, and tag-based similarity.
"""

from typing import Optional, List, Tuple
from dataclasses import dataclass
import structlog
from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from data_pipeline.models import ONetOccupation

logger = structlog.get_logger(__name__)


@dataclass
class ONetMatch:
    """
    Result of matching a title to an O*NET occupation.

    Attributes:
        onet_code: O*NET SOC code (e.g., "15-1252.00")
        title: O*NET occupation title
        confidence: Match confidence score (0.0 to 1.0)
        match_type: Type of match - 'exact', 'alternate', 'fuzzy', or 'tags'
        riasec: Dictionary of RIASEC scores {R, I, A, S, E, C}
    """
    onet_code: str
    title: str
    confidence: float
    match_type: str
    riasec: dict


class ONetMatcher:
    """
    Match normalized titles to O*NET occupations.

    This class loads O*NET data into memory and provides multiple matching
    strategies including exact matching, fuzzy matching, and tag-based matching.

    Attributes:
        session: SQLAlchemy database session
        exact_titles: Dictionary mapping lowercase titles to O*NET occupations
        all_titles: List of (title, occupation) tuples for fuzzy matching
        tags_index: Dictionary mapping tags to lists of occupations
    """

    # Matching thresholds
    FUZZY_THRESHOLD = 85  # Minimum similarity score for fuzzy matches (out of 100)
    TAG_THRESHOLD = 0.70  # Minimum tag overlap ratio for tag-based matches

    def __init__(self, db_session: Session):
        """
        Initialize the O*NET matcher.

        Args:
            db_session: SQLAlchemy database session for loading O*NET data
        """
        self.session = db_session
        self.exact_titles: dict[str, ONetOccupation] = {}
        self.all_titles: List[Tuple[str, ONetOccupation]] = []
        self.tags_index: dict[str, List[ONetOccupation]] = {}
        self._load_onet_data()
        logger.info("onet_matcher_initialized",
                   occupations_count=len(self.exact_titles),
                   titles_count=len(self.all_titles))

    def _load_onet_data(self) -> None:
        """
        Load O*NET data into memory for fast matching.

        This method loads all O*NET occupations from the database and builds
        indexes for exact matching, fuzzy matching, and tag-based matching.
        """
        logger.info("loading_onet_data")

        try:
            occupations = self.session.query(ONetOccupation).all()

            for occ in occupations:
                # Exact title match index
                title_lower = occ.title.lower()
                self.exact_titles[title_lower] = occ
                self.all_titles.append((title_lower, occ))

                # Alternate titles
                if occ.alternate_titles:
                    for alt in occ.alternate_titles:
                        if isinstance(alt, str) and alt.strip():
                            alt_lower = alt.lower()
                            self.exact_titles[alt_lower] = occ
                            self.all_titles.append((alt_lower, occ))

                # Tags index
                if occ.tags:
                    for tag in occ.tags:
                        if isinstance(tag, str) and tag.strip():
                            tag_lower = tag.lower()
                            if tag_lower not in self.tags_index:
                                self.tags_index[tag_lower] = []
                            self.tags_index[tag_lower].append(occ)

            logger.info("onet_data_loaded",
                       occupations=len(occupations),
                       exact_titles=len(self.exact_titles),
                       tags=len(self.tags_index))

        except Exception as e:
            logger.error("onet_data_load_failed", error=str(e))
            raise

    def match(self, normalized_title: str) -> Optional[ONetMatch]:
        """
        Attempt to match a normalized title to O*NET.

        This method tries multiple matching strategies in order:
        1. Exact match against primary and alternate titles
        2. Fuzzy match using token-based similarity
        3. Tag-based matching using keyword overlap

        Args:
            normalized_title: Normalized lowercase title to match

        Returns:
            ONetMatch if confidence > 0.70, else None

        Example:
            matcher.match("software developer")
            # Returns: ONetMatch(onet_code="15-1252.00", title="Software Developers",
            #                    confidence=1.0, match_type="exact", riasec={...})
        """
        if not normalized_title:
            logger.warning("match_empty_title")
            return None

        title_lower = normalized_title.lower().strip()

        logger.debug("attempting_match", title=title_lower)

        # 1. Exact match
        if title_lower in self.exact_titles:
            occ = self.exact_titles[title_lower]
            result = ONetMatch(
                onet_code=occ.onet_code,
                title=occ.title,
                confidence=1.0,
                match_type='exact',
                riasec=occ.riasec_dict
            )
            logger.info("exact_match_found", title=title_lower, onet_code=occ.onet_code)
            return result

        # 2. Fuzzy match
        fuzzy_match = self._fuzzy_match(title_lower)
        if fuzzy_match:
            logger.info("fuzzy_match_found",
                       title=title_lower,
                       onet_code=fuzzy_match.onet_code,
                       confidence=fuzzy_match.confidence)
            return fuzzy_match

        # 3. Tag-based matching
        tag_match = self._tag_match(title_lower)
        if tag_match:
            logger.info("tag_match_found",
                       title=title_lower,
                       onet_code=tag_match.onet_code,
                       confidence=tag_match.confidence)
            return tag_match

        logger.debug("no_match_found", title=title_lower)
        return None

    def _fuzzy_match(self, title: str) -> Optional[ONetMatch]:
        """
        Perform fuzzy matching using rapidfuzz.

        Args:
            title: Normalized title to match

        Returns:
            ONetMatch if similarity >= FUZZY_THRESHOLD, else None
        """
        if not self.all_titles:
            return None

        try:
            # Extract top 3 matches
            matches = process.extract(
                title,
                [t[0] for t in self.all_titles],
                scorer=fuzz.token_sort_ratio,
                limit=3
            )

            if matches and matches[0][1] >= self.FUZZY_THRESHOLD:
                best_title, score, _ = matches[0]
                confidence = score / 100.0

                # Find the occupation for this title
                occ = self.exact_titles.get(best_title)
                if not occ:
                    logger.warning("fuzzy_match_occupation_not_found", title=best_title)
                    return None

                logger.debug("fuzzy_match_details",
                           input_title=title,
                           matched_title=best_title,
                           score=score)

                return ONetMatch(
                    onet_code=occ.onet_code,
                    title=occ.title,
                    confidence=confidence,
                    match_type='fuzzy',
                    riasec=occ.riasec_dict
                )

        except Exception as e:
            logger.error("fuzzy_match_error", title=title, error=str(e))

        return None

    def _tag_match(self, title: str) -> Optional[ONetMatch]:
        """
        Perform tag-based matching using keyword overlap.

        This method extracts words from the title and finds occupations
        with matching tags, scoring based on tag overlap.

        Args:
            title: Normalized title to match

        Returns:
            ONetMatch if tag overlap >= TAG_THRESHOLD, else None
        """
        # Extract words from title (filter out common stop words)
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for'}
        title_words = set(word for word in title.split() if word not in stop_words and len(word) > 2)

        if not title_words:
            return None

        best_match: Optional[ONetOccupation] = None
        best_score = 0.0

        # Find occupations with matching tags
        matching_occupations: dict[str, int] = {}  # onet_code -> overlap count

        for word in title_words:
            if word in self.tags_index:
                for occ in self.tags_index[word]:
                    code = occ.onet_code
                    matching_occupations[code] = matching_occupations.get(code, 0) + 1

        # Score each matching occupation
        for occ_code, overlap_count in matching_occupations.items():
            # Find the occupation object
            occ = next((o for _, o in self.all_titles if o.onet_code == occ_code), None)
            if not occ or not occ.tags:
                continue

            # Calculate overlap score
            occ_tags = set(str(tag).lower() for tag in occ.tags if isinstance(tag, str))
            overlap = len(title_words & occ_tags)

            # Score is ratio of overlap to the larger set
            score = overlap / max(len(title_words), len(occ_tags))

            if score > best_score:
                best_score = score
                best_match = occ

        # Return if above threshold
        if best_match and best_score >= self.TAG_THRESHOLD:
            logger.debug("tag_match_details",
                        title=title,
                        matched_onet=best_match.onet_code,
                        score=best_score)

            return ONetMatch(
                onet_code=best_match.onet_code,
                title=best_match.title,
                confidence=best_score,
                match_type='tags',
                riasec=best_match.riasec_dict
            )

        return None

    def batch_match(self, titles: List[str]) -> dict[str, Optional[ONetMatch]]:
        """
        Match multiple titles to O*NET occupations.

        This is a convenience method for matching multiple titles at once.

        Args:
            titles: List of normalized titles to match

        Returns:
            Dictionary mapping each title to its match result (or None)
        """
        results = {}

        for title in titles:
            try:
                results[title] = self.match(title)
            except Exception as e:
                logger.error("batch_match_error", title=title, error=str(e))
                results[title] = None

        matched_count = sum(1 for match in results.values() if match is not None)
        logger.info("batch_match_complete",
                   total=len(titles),
                   matched=matched_count,
                   match_rate=matched_count / len(titles) if titles else 0)

        return results
