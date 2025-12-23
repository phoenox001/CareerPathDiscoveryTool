"""
Unit tests for SQLAlchemy models.
"""

import hashlib
import uuid
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from data_pipeline.models import (
    CareerCategory,
    CategoryAlias,
    CategoryResource,
    ScrapedItem,
    ONetOccupation,
    PipelineRun
)


class TestCareerCategory:
    """Test CareerCategory model."""

    def test_create_career_category(self, test_session: Session):
        """Test creating a career category with all fields."""
        category = CareerCategory(
            slug="data-scientist",
            title_de="Datenwissenschaftler",
            title_en="Data Scientist",
            category_type="occupation",
            description_de="Analysiert Daten",
            description_en="Analyzes data",
            riasec_r=Decimal("0.20"),
            riasec_i=Decimal("0.90"),
            riasec_a=Decimal("0.10"),
            riasec_s=Decimal("0.30"),
            riasec_e=Decimal("0.40"),
            riasec_c=Decimal("0.60"),
        )

        test_session.add(category)
        test_session.commit()

        assert category.id is not None
        assert category.slug == "data-scientist"
        assert category.title_de == "Datenwissenschaftler"
        assert category.category_type == "occupation"
        assert category.created_at is not None
        assert category.updated_at is not None

    def test_career_category_riasec_dict(self, sample_career_category: CareerCategory):
        """Test riasec_dict property returns correct dictionary."""
        riasec_dict = sample_career_category.riasec_dict

        assert isinstance(riasec_dict, dict)
        assert len(riasec_dict) == 6
        assert riasec_dict["R"] == 0.33
        assert riasec_dict["I"] == 0.83
        assert riasec_dict["A"] == 0.17
        assert riasec_dict["S"] == 0.17
        assert riasec_dict["E"] == 0.33
        assert riasec_dict["C"] == 0.50

    def test_career_category_riasec_top_codes(self, sample_career_category: CareerCategory):
        """Test riasec_top_codes property returns top 3 codes."""
        top_codes = sample_career_category.riasec_top_codes

        assert isinstance(top_codes, str)
        assert len(top_codes) == 3
        # Top 3 should be I, C, R or I, C, E (0.83, 0.50, 0.33)
        assert top_codes[0] == "I"  # Highest score
        assert "C" in top_codes  # Second highest

    def test_career_category_with_null_riasec(self, test_session: Session):
        """Test riasec_dict with null values."""
        category = CareerCategory(
            slug="test-category",
            title_de="Test",
            category_type="occupation"
        )

        test_session.add(category)
        test_session.commit()

        riasec_dict = category.riasec_dict
        assert all(v == 0.0 for v in riasec_dict.values())

    def test_career_category_repr(self, sample_career_category: CareerCategory):
        """Test __repr__ method."""
        repr_str = repr(sample_career_category)

        assert "CareerCategory" in repr_str
        assert "software-developer" in repr_str
        assert "Software-Entwickler" in repr_str
        assert "occupation" in repr_str

    def test_career_category_relationships(self, test_session: Session, sample_career_category: CareerCategory):
        """Test relationships with aliases and resources."""
        # Add alias
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Software Engineer",
            alias_normalized="software engineer"
        )
        test_session.add(alias)

        # Add resource
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Example Jobs",
            url="https://example.com"
        )
        test_session.add(resource)
        test_session.commit()

        test_session.refresh(sample_career_category)

        assert len(sample_career_category.aliases) == 1
        assert sample_career_category.aliases[0].alias == "Software Engineer"
        assert len(sample_career_category.resources) == 1
        assert sample_career_category.resources[0].title == "Example Jobs"

    def test_career_category_hierarchy(self, test_session: Session):
        """Test parent-child hierarchy relationships."""
        # Create parent category
        parent = CareerCategory(
            slug="technology",
            title_de="Technologie",
            category_type="field",
            hierarchy_level=0
        )
        test_session.add(parent)
        test_session.commit()

        # Create child category
        child = CareerCategory(
            slug="software-development",
            title_de="Softwareentwicklung",
            category_type="occupation",
            parent_category_id=parent.id,
            hierarchy_level=1
        )
        test_session.add(child)
        test_session.commit()

        test_session.refresh(parent)
        test_session.refresh(child)

        assert child.parent_category_id == parent.id
        assert child.parent == parent
        assert parent.children[0] == child

    def test_career_category_cascade_delete(self, test_session: Session, sample_career_category: CareerCategory):
        """Test cascade delete of aliases and resources."""
        # Add alias and resource
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Test",
            alias_normalized="test"
        )
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="test",
            title="Test",
            url="https://test.com"
        )
        test_session.add_all([alias, resource])
        test_session.commit()

        alias_id = alias.id
        resource_id = resource.id

        # Delete category
        test_session.delete(sample_career_category)
        test_session.commit()

        # Check that alias and resource were deleted
        assert test_session.query(CategoryAlias).filter_by(id=alias_id).first() is None
        assert test_session.query(CategoryResource).filter_by(id=resource_id).first() is None


class TestCategoryAlias:
    """Test CategoryAlias model."""

    def test_create_category_alias(self, test_session: Session, sample_career_category: CareerCategory):
        """Test creating a category alias."""
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Programmierer",
            alias_normalized="programmierer",
            language="de",
            source="manual",
            frequency=10
        )

        test_session.add(alias)
        test_session.commit()

        assert alias.id is not None
        assert alias.category_id == sample_career_category.id
        assert alias.alias == "Programmierer"
        assert alias.alias_normalized == "programmierer"
        assert alias.language == "de"
        assert alias.frequency == 10

    def test_category_alias_normalized(self, test_session: Session, sample_career_category: CareerCategory):
        """Test normalized alias is indexed."""
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Software Developer",
            alias_normalized="software developer"
        )

        test_session.add(alias)
        test_session.commit()

        # Query by normalized alias
        found = test_session.query(CategoryAlias).filter_by(
            alias_normalized="software developer"
        ).first()

        assert found is not None
        assert found.id == alias.id

    def test_category_alias_repr(self, test_session: Session, sample_career_category: CareerCategory):
        """Test __repr__ method."""
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Test Alias",
            alias_normalized="test alias"
        )

        test_session.add(alias)
        test_session.commit()

        repr_str = repr(alias)
        assert "CategoryAlias" in repr_str
        assert "Test Alias" in repr_str

    def test_category_alias_unique_constraint(self, test_session: Session, sample_career_category: CareerCategory):
        """Test unique constraint on category_id + alias_normalized."""
        alias1 = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Developer",
            alias_normalized="developer"
        )
        test_session.add(alias1)
        test_session.commit()

        # Try to add duplicate
        alias2 = CategoryAlias(
            category_id=sample_career_category.id,
            alias="DEVELOPER",
            alias_normalized="developer"  # Same normalized form
        )
        test_session.add(alias2)

        with pytest.raises(Exception):  # IntegrityError
            test_session.commit()


class TestCategoryResource:
    """Test CategoryResource model."""

    def test_create_category_resource(self, test_session: Session, sample_career_category: CareerCategory):
        """Test creating a category resource."""
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Software Developer Jobs",
            url="https://jobs.example.com/software-developer",
            description="Job listings for software developers",
            is_primary=True,
            display_order=1
        )

        test_session.add(resource)
        test_session.commit()

        assert resource.id is not None
        assert resource.category_id == sample_career_category.id
        assert resource.resource_type == "job_board"
        assert resource.title == "Software Developer Jobs"
        assert resource.is_primary is True
        assert resource.display_order == 1
        assert resource.created_at is not None

    def test_category_resource_types(self, test_session: Session, sample_career_category: CareerCategory):
        """Test different resource types."""
        resource_types = ["job_board", "education", "certification", "community", "tool"]

        for rtype in resource_types:
            resource = CategoryResource(
                category_id=sample_career_category.id,
                resource_type=rtype,
                title=f"{rtype} resource",
                url=f"https://example.com/{rtype}"
            )
            test_session.add(resource)

        test_session.commit()

        # Query by type
        job_boards = test_session.query(CategoryResource).filter_by(
            resource_type="job_board"
        ).all()

        assert len(job_boards) == 1

    def test_category_resource_repr(self, test_session: Session, sample_career_category: CareerCategory):
        """Test __repr__ method."""
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="test",
            title="Test Resource",
            url="https://test.com"
        )

        test_session.add(resource)
        test_session.commit()

        repr_str = repr(resource)
        assert "CategoryResource" in repr_str
        assert "test" in repr_str
        assert "Test Resource" in repr_str


class TestScrapedItem:
    """Test ScrapedItem model."""

    def test_create_scraped_item(self, test_session: Session):
        """Test creating a scraped item."""
        content_hash = hashlib.sha256(b"test content").hexdigest()

        item = ScrapedItem(
            source_name="test_scraper",
            source_url="https://example.com/item/1",
            source_id="item_1",
            raw_title="Software Developer",
            raw_description="Job description",
            raw_location="Berlin",
            raw_company="Tech Corp",
            raw_data={"key": "value"},
            processing_status="pending",
            content_hash=content_hash
        )

        test_session.add(item)
        test_session.commit()

        assert item.id is not None
        assert item.source_name == "test_scraper"
        assert item.processing_status == "pending"
        assert item.content_hash == content_hash
        assert item.scraped_at is not None

    def test_scraped_item_status_enum(self, test_session: Session):
        """Test different processing status values."""
        statuses = ["pending", "processing", "completed", "failed"]

        for status in statuses:
            item = ScrapedItem(
                source_name="test",
                raw_title=f"Item {status}",
                processing_status=status,
                content_hash=hashlib.sha256(status.encode()).hexdigest()
            )
            test_session.add(item)

        test_session.commit()

        # Query by status
        pending = test_session.query(ScrapedItem).filter_by(
            processing_status="pending"
        ).all()

        assert len(pending) == 1

    def test_scraped_item_content_hash(self, test_session: Session):
        """Test content hash for deduplication."""
        raw_content = "Unique job posting content"
        content_hash = hashlib.sha256(raw_content.encode()).hexdigest()

        item1 = ScrapedItem(
            source_name="source1",
            raw_title=raw_content,
            content_hash=content_hash
        )

        test_session.add(item1)
        test_session.commit()

        # Query by content hash
        found = test_session.query(ScrapedItem).filter_by(
            content_hash=content_hash
        ).first()

        assert found is not None
        assert found.id == item1.id

    def test_scraped_item_repr(self, test_session: Session):
        """Test __repr__ method."""
        item = ScrapedItem(
            source_name="test_source",
            raw_title="A very long job title that should be truncated in the repr",
            processing_status="pending",
            content_hash="abc123"
        )

        test_session.add(item)
        test_session.commit()

        repr_str = repr(item)
        assert "ScrapedItem" in repr_str
        assert "test_source" in repr_str
        assert "pending" in repr_str


class TestONetOccupation:
    """Test ONetOccupation model."""

    def test_create_onet_occupation(self, test_session: Session):
        """Test creating an O*NET occupation."""
        occupation = ONetOccupation(
            onet_code="11-1021.00",
            title="General and Operations Managers",
            title_de="Betriebs- und Geschäftsführer",
            description="Plan, direct, or coordinate operations.",
            riasec_r=Decimal("0.33"),
            riasec_i=Decimal("0.50"),
            riasec_a=Decimal("0.17"),
            riasec_s=Decimal("0.33"),
            riasec_e=Decimal("0.83"),
            riasec_c=Decimal("0.67"),
            tags=["management", "operations"],
            alternate_titles=["Operations Manager", "General Manager"],
            onet_version="28.0"
        )

        test_session.add(occupation)
        test_session.commit()

        assert occupation.onet_code == "11-1021.00"
        assert occupation.title == "General and Operations Managers"
        assert occupation.loaded_at is not None

    def test_onet_occupation_riasec_dict(self, test_session: Session):
        """Test riasec_dict property."""
        occupation = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers",
            riasec_r=Decimal("0.33"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.17"),
            riasec_s=Decimal("0.17"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.50")
        )

        test_session.add(occupation)
        test_session.commit()

        riasec_dict = occupation.riasec_dict
        assert riasec_dict["I"] == 0.83
        assert riasec_dict["C"] == 0.50

    def test_onet_occupation_repr(self, test_session: Session):
        """Test __repr__ method."""
        occupation = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers"
        )

        test_session.add(occupation)
        test_session.commit()

        repr_str = repr(occupation)
        assert "ONetOccupation" in repr_str
        assert "15-1252.00" in repr_str
        assert "Software Developers" in repr_str


class TestPipelineRun:
    """Test PipelineRun model."""

    def test_create_pipeline_run(self, test_session: Session):
        """Test creating a pipeline run."""
        run = PipelineRun(
            phase="scraping",
            status="running",
            items_processed=100,
            items_created=95,
            items_updated=0,
            items_failed=5,
            llm_tokens_used=1000,
            llm_cost_usd=Decimal("0.0020"),
            config={"source": "test"},
            errors=[],
            created_by="test_user"
        )

        test_session.add(run)
        test_session.commit()

        assert run.id is not None
        assert run.phase == "scraping"
        assert run.status == "running"
        assert run.items_processed == 100
        assert run.started_at is not None

    def test_pipeline_run_status_transitions(self, test_session: Session):
        """Test status transitions."""
        run = PipelineRun(
            phase="matching",
            status="running"
        )

        test_session.add(run)
        test_session.commit()

        # Update status
        run.status = "completed"
        test_session.commit()

        test_session.refresh(run)
        assert run.status == "completed"

    def test_pipeline_run_repr(self, test_session: Session):
        """Test __repr__ method."""
        run = PipelineRun(
            phase="validation",
            status="running"
        )

        test_session.add(run)
        test_session.commit()

        repr_str = repr(run)
        assert "PipelineRun" in repr_str
        assert "validation" in repr_str
        assert "running" in repr_str


class TestForeignKeyRelationships:
    """Test foreign key relationships between models."""

    def test_scraped_item_to_category(self, test_session: Session, sample_career_category: CareerCategory):
        """Test foreign key from ScrapedItem to CareerCategory."""
        item = ScrapedItem(
            source_name="test",
            raw_title="Test",
            matched_category_id=sample_career_category.id,
            content_hash="test123"
        )

        test_session.add(item)
        test_session.commit()

        assert item.matched_category_id == sample_career_category.id

    def test_category_alias_cascade_delete(self, test_session: Session, sample_career_category: CareerCategory):
        """Test cascade delete from category to alias."""
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Test",
            alias_normalized="test"
        )

        test_session.add(alias)
        test_session.commit()

        category_id = sample_career_category.id
        alias_id = alias.id

        # Delete category
        test_session.delete(sample_career_category)
        test_session.commit()

        # Alias should be deleted
        found_alias = test_session.query(CategoryAlias).filter_by(id=alias_id).first()
        assert found_alias is None
