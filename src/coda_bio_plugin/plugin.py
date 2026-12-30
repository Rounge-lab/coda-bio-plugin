from importlib import metadata

from workflow_coda.components import PluginMetadata
from workflow_coda.plugins import ReportPlugin

from .annotation.components import ANNOTATION_COMPONENTS
from .annotation.verifier import GENBANK_VERIFIER
from .checkv.components import CHECKV_COMPONENTS
from .checkv.multi_components import CHECKV_MULTI_COMPONENTS
from .checkv.verifier import CHECKV_VERIFIER
from .fastp.components import FASTP_COMPONENTS
from .fastp.multi_components import FASTP_MULTI_COMPONENTS
from .fastp.verifier import FASTP_VERIFIER
from .fastqc.components import FASTQC_COMPONENTS
from .fastqc.multi_components import FASTQC_MULTI_COMPONENTS
from .fastqc.verifier import FASTQC_VERIFIER
from .quast.components import QUAST_COMPONENTS
from .quast.verifier import QUAST_VERIFIERS
from .taxonomy.components import TAXONOMY_COMPONENTS
from .taxonomy.verifier import TAXONOMY_VERIFIERS

SUPPORTED_MANIFEST_SCHEMA_VERSIONS = {"0.5.0"}


def get_plugin() -> ReportPlugin:
    """The coda-bio plugin: officially supported bioinformatics components."""
    return ReportPlugin(
        metadata=PluginMetadata(
            id="bio",
            name="Officially supported bioinformatics report components",
            version=metadata.version("coda-bio-plugin"),
            description=(
                "Officially supported workflow-coda components, specifically "
                "for the field of bioinformatics."
            ),
            supported_schema_versions=frozenset(SUPPORTED_MANIFEST_SCHEMA_VERSIONS),
        ),
        components=(
            FASTQC_COMPONENTS
            + FASTP_COMPONENTS
            + FASTQC_MULTI_COMPONENTS
            + FASTP_MULTI_COMPONENTS
            + QUAST_COMPONENTS
            + CHECKV_COMPONENTS
            + CHECKV_MULTI_COMPONENTS
            + TAXONOMY_COMPONENTS
            + ANNOTATION_COMPONENTS
        ),
        artifact_verifiers=(
            FASTQC_VERIFIER,
            FASTP_VERIFIER,
            *QUAST_VERIFIERS,
            CHECKV_VERIFIER,
            *TAXONOMY_VERIFIERS,
            GENBANK_VERIFIER,
        ),
    )
