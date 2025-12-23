"""
Tests for resource linking module.
"""

import pytest
from urllib.parse import quote_plus

from data_pipeline.pipeline.enrichment.resource_linker import ResourceLinker


class TestResourceLinker:
    """Test the ResourceLinker class."""

    @pytest.fixture
    def linker(self):
        """Create a ResourceLinker instance for testing."""
        return ResourceLinker()

    @pytest.fixture
    def sample_occupation(self):
        """Sample occupation category."""
        return {
            "title_de": "Software-Entwickler",
            "category_type": "occupation",
            "industry_tags": ["technology", "software"]
        }

    @pytest.fixture
    def sample_study_program(self):
        """Sample study program category."""
        return {
            "title_de": "Informatik",
            "category_type": "study_field",
            "industry_tags": ["technology", "it"]
        }

    @pytest.fixture
    def sample_apprenticeship(self):
        """Sample apprenticeship category."""
        return {
            "title_de": "Fachinformatiker",
            "category_type": "apprenticeship_type",
            "industry_tags": ["technology"]
        }

    def test_generate_resources_returns_list(self, linker, sample_occupation):
        """Test generate_resources returns list of resources."""
        resources = linker.generate_resources(sample_occupation)

        assert isinstance(resources, list)
        assert len(resources) > 0
        assert all(isinstance(r, dict) for r in resources)

    def test_generate_resources_missing_title_raises_error(self, linker):
        """Test generate_resources raises error when title_de is missing."""
        category = {"category_type": "occupation"}

        with pytest.raises(ValueError, match="Category must have title_de"):
            linker.generate_resources(category)

    def test_generate_resources_has_required_fields(self, linker, sample_occupation):
        """Test all resources have required fields."""
        resources = linker.generate_resources(sample_occupation)

        required_fields = ["resource_type", "title", "url", "is_primary", "display_order"]

        for resource in resources:
            for field in required_fields:
                assert field in resource

    def test_generate_job_board_links_for_occupation(self, linker, sample_occupation):
        """Test _generate_job_board_links generates links for occupations."""
        resources = linker._generate_job_board_links(
            sample_occupation,
            quote_plus("Software-Entwickler")
        )

        assert len(resources) == 3
        assert all(r["resource_type"] == "job_board" for r in resources)

        # Check primary status - first two are primary, third is not
        assert resources[0]["is_primary"]
        assert resources[1]["is_primary"]
        assert not resources[2]["is_primary"]

        # Check URLs
        urls = [r["url"] for r in resources]
        assert any("indeed.com" in url for url in urls)
        assert any("linkedin.com" in url for url in urls)
        assert any("stepstone.de" in url for url in urls)

    def test_generate_job_board_links_not_for_apprenticeship(self, linker, sample_apprenticeship):
        """Test _generate_job_board_links returns empty for apprenticeships."""
        resources = linker._generate_job_board_links(
            sample_apprenticeship,
            quote_plus("Fachinformatiker")
        )

        assert len(resources) == 0

    def test_generate_study_program_links_for_study_field(self, linker, sample_study_program):
        """Test _generate_study_program_links for study programs."""
        resources = linker._generate_study_program_links(
            sample_study_program,
            quote_plus("Informatik")
        )

        assert len(resources) == 2
        assert all(r["resource_type"] == "study_programs" for r in resources)
        # First is primary, second is not
        assert resources[0]["is_primary"]
        assert not resources[1]["is_primary"]

        # Check URLs
        urls = [r["url"] for r in resources]
        assert any("hochschulkompass.de" in url for url in urls)
        assert any("studycheck.de" in url for url in urls)

    def test_generate_study_program_links_for_occupation(self, linker, sample_occupation):
        """Test _generate_study_program_links includes links for occupations."""
        resources = linker._generate_study_program_links(
            sample_occupation,
            quote_plus("Software-Entwickler")
        )

        assert len(resources) == 2
        # Not primary for occupations
        assert not resources[0]["is_primary"]

    def test_generate_study_program_links_not_for_apprenticeship(self, linker, sample_apprenticeship):
        """Test _generate_study_program_links returns empty for apprenticeships."""
        resources = linker._generate_study_program_links(
            sample_apprenticeship,
            quote_plus("Fachinformatiker")
        )

        assert len(resources) == 0

    def test_generate_apprenticeship_links_for_apprenticeship(self, linker, sample_apprenticeship):
        """Test _generate_apprenticeship_links for apprenticeships."""
        resources = linker._generate_apprenticeship_links(
            sample_apprenticeship,
            quote_plus("Fachinformatiker")
        )

        assert len(resources) == 2
        assert all(r["resource_type"] == "apprenticeship_search" for r in resources)
        # First is primary, second is not
        assert resources[0]["is_primary"]
        assert not resources[1]["is_primary"]

        # Check URLs
        urls = [r["url"] for r in resources]
        assert any("arbeitsagentur.de" in url for url in urls)
        assert any("azubi.de" in url for url in urls)

    def test_generate_apprenticeship_links_for_occupation(self, linker, sample_occupation):
        """Test _generate_apprenticeship_links includes links for occupations."""
        resources = linker._generate_apprenticeship_links(
            sample_occupation,
            quote_plus("Software-Entwickler")
        )

        assert len(resources) == 2
        # Not primary for occupations
        assert not resources[0]["is_primary"]

    def test_generate_salary_links(self, linker, sample_occupation):
        """Test _generate_salary_links generates correct URLs."""
        resources = linker._generate_salary_links(
            sample_occupation,
            quote_plus("Software-Entwickler")
        )

        assert len(resources) == 2
        assert all(r["resource_type"] == "salary_info" for r in resources)
        assert all(not r["is_primary"] for r in resources)

        # Check URLs
        urls = [r["url"] for r in resources]
        assert any("glassdoor.de" in url for url in urls)
        assert any("gehalt.de" in url for url in urls)

    def test_generate_official_links(self, linker, sample_occupation):
        """Test _generate_official_links includes BERUFENET."""
        resources = linker._generate_official_links(
            sample_occupation,
            quote_plus("Software-Entwickler")
        )

        assert len(resources) == 1
        assert resources[0]["resource_type"] == "official_info"
        assert "BERUFENET" in resources[0]["title"]
        assert "berufenet.arbeitsagentur.de" in resources[0]["url"]
        assert not resources[0]["is_primary"]

    def test_url_encoding_with_special_characters(self, linker):
        """Test URL encoding handles special characters correctly."""
        category = {
            "title_de": "Kaufmann/-frau für Büromanagement",
            "category_type": "apprenticeship_type",
            "industry_tags": []
        }

        resources = linker.generate_resources(category)

        # All URLs should be properly encoded
        job_and_search_urls = [
            r["url"] for r in resources
            if r["resource_type"] in ["job_board", "study_programs", "apprenticeship_search", "salary_info", "official_info"]
        ]

        for url in job_and_search_urls:
            # Should not contain unencoded spaces
            assert " " not in url
            # Should contain encoded characters in the search query part
            assert "+" in url or "%20" in url or "%2F" in url or "%C3" in url  # %C3 for ü

    def test_generate_community_links_tech_industry(self, linker):
        """Test _generate_community_links for tech industry."""
        category = {
            "title_de": "Software-Entwickler",
            "category_type": "occupation",
            "industry_tags": ["tech", "software"]
        }

        resources = linker._generate_community_links(category)

        assert len(resources) > 0
        assert all(r["resource_type"] == "community" for r in resources)

        # Should include tech communities
        urls = [r["url"] for r in resources]
        assert any("de_EDV" in url for url in urls)

    def test_generate_community_links_finance_industry(self, linker):
        """Test _generate_community_links for finance industry."""
        category = {
            "title_de": "Finanzanalyst",
            "category_type": "occupation",
            "industry_tags": ["finance"]
        }

        resources = linker._generate_community_links(category)

        assert len(resources) > 0
        urls = [r["url"] for r in resources]
        assert any("Finanzen" in url for url in urls)

    def test_generate_community_links_healthcare_industry(self, linker):
        """Test _generate_community_links for healthcare industry."""
        category = {
            "title_de": "Krankenpfleger",
            "category_type": "occupation",
            "industry_tags": ["healthcare"]
        }

        resources = linker._generate_community_links(category)

        urls = [r["url"] for r in resources]
        assert any("Pflege" in url for url in urls)

    def test_generate_community_links_engineering_industry(self, linker):
        """Test _generate_community_links for engineering industry."""
        category = {
            "title_de": "Maschinenbauingenieur",
            "category_type": "occupation",
            "industry_tags": ["engineering"]
        }

        resources = linker._generate_community_links(category)

        urls = [r["url"] for r in resources]
        assert any("engineering" in url or "vdi.de" in url for url in urls)

    def test_generate_community_links_default_fallback(self, linker):
        """Test _generate_community_links provides default community."""
        category = {
            "title_de": "Unknown Career",
            "category_type": "occupation",
            "industry_tags": []
        }

        resources = linker._generate_community_links(category)

        # Should return at least one default community
        assert len(resources) == 1
        assert "arbeitsleben" in resources[0]["url"]

    def test_generate_community_links_deduplication(self, linker):
        """Test _generate_community_links deduplicates communities."""
        category = {
            "title_de": "Software Engineer",
            "category_type": "occupation",
            "industry_tags": ["tech", "software", "it"]  # All map to same communities
        }

        resources = linker._generate_community_links(category)

        # Check no duplicate URLs
        urls = [r["url"] for r in resources]
        assert len(urls) == len(set(urls))

    def test_resource_priority_and_ordering(self, linker, sample_occupation):
        """Test resources have appropriate display order."""
        resources = linker.generate_resources(sample_occupation)

        # Job boards should have lower order (1-3)
        job_boards = [r for r in resources if r["resource_type"] == "job_board"]
        assert all(r["display_order"] < 10 for r in job_boards)

        # Study programs should be 10-19
        study = [r for r in resources if r["resource_type"] == "study_programs"]
        assert all(10 <= r["display_order"] < 20 for r in study)

        # Apprenticeships should be 20-29
        apprentice = [r for r in resources if r["resource_type"] == "apprenticeship_search"]
        assert all(20 <= r["display_order"] < 30 for r in apprentice)

    def test_different_category_types_get_appropriate_resources(self, linker):
        """Test different category types get appropriate resource mixes."""
        occupation = {
            "title_de": "Test Occupation",
            "category_type": "occupation",
            "industry_tags": []
        }

        study_field = {
            "title_de": "Test Study",
            "category_type": "study_field",
            "industry_tags": []
        }

        apprenticeship = {
            "title_de": "Test Apprentice",
            "category_type": "apprenticeship_type",
            "industry_tags": []
        }

        occ_resources = linker.generate_resources(occupation)
        study_resources = linker.generate_resources(study_field)
        app_resources = linker.generate_resources(apprenticeship)

        # Occupations should have job boards as primary
        occ_job_boards = [r for r in occ_resources if r["resource_type"] == "job_board"]
        assert any(r["is_primary"] for r in occ_job_boards)

        # Study fields should have study programs as primary
        study_programs = [r for r in study_resources if r["resource_type"] == "study_programs"]
        assert any(r["is_primary"] for r in study_programs)

        # Apprenticeships should have apprenticeship search as primary
        app_search = [r for r in app_resources if r["resource_type"] == "apprenticeship_search"]
        assert any(r["is_primary"] for r in app_search)

    def test_all_resources_have_valid_urls(self, linker, sample_occupation):
        """Test all generated resources have valid URLs."""
        resources = linker.generate_resources(sample_occupation)

        for resource in resources:
            url = resource["url"]
            assert url.startswith("http://") or url.startswith("https://")
            assert len(url) > 10

    def test_all_resources_have_german_titles(self, linker, sample_occupation):
        """Test all resource titles are in German."""
        resources = linker.generate_resources(sample_occupation)

        german_indicators = [
            "Stellenangebote", "Studiengänge", "Ausbildungsplätze",
            "Gehaltsinformationen", "Gehalt", "BERUFENET", "Community",
            "r/", "VDI", "Ausbildung"  # Community links may have these
        ]

        for resource in resources:
            title = resource["title"]
            assert any(indicator in title for indicator in german_indicators), f"Title '{title}' doesn't match German indicators"
