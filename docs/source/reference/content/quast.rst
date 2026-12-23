===============
QUAST reference
===============

Artifact formats
----------------

QUAST artifacts contain UTF-8 tab-separated text. Each artifact represents
one independently supplied report or reference-summary matrix.

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Format
     - Content
   * - ``bio.quast_report``
     - Main report, including reference-free reports.
   * - ``bio.quast_misassemblies_report``
     - Detailed misassemblies report, including supplied mismatch and indel
       measurements.
   * - ``bio.quast_unaligned_report``
     - Detailed unaligned report.
   * - ``bio.quast_summary``
     - Reference-by-assembly summary matrix with an explicitly selected metric.

Report tables begin with ``Assembly`` followed by assembly names. Each
subsequent row contains a metric label and one value per assembly.

Summary matrices begin with ``Assemblies`` followed by assembly names. Each
subsequent row contains a reference label and one value per assembly.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Aspect
     - Behavior
   * - Structure
     - Headers, row widths, non-empty labels, and non-empty cells are checked.
       Duplicate assembly names and duplicate normalized row labels are
       rejected. NUL characters are rejected.
   * - Ordering
     - Assembly order, row order, original labels, indentation, and cell text
       are preserved.
   * - Recognized metrics
     - Supported counts and lengths must be non-negative integers. Supported
       numeric measurements must be finite and non-negative. Percentages
       must also be at most 100.
   * - Unknown metrics
     - Retained as literal text without guessed numeric semantics.
   * - Unavailable values
     - A dash, ``-``, is a reported unavailable value, not zero. Empty cells
       are rejected.
   * - Missing metrics
     - An absent row is distinct from a present row containing dashes.
   * - Compound counts
     - ``# unaligned contigs`` accepts producer-style values such as
       ``933 + 18 part``, preserving fully and partially unaligned counts.
   * - Empty reports
     - Header-only tables are structurally valid. Verifier requirements and
       component availability checks determine whether they are sufficient.
   * - Verification
     - Checks supported structure, values, and explicitly requested metric
       presence. It does not assign biological quality decisions.

Trailing blank lines are permitted. Blank lines within the table are rejected.
Cells are interpreted as literal TSV fields, not CSV-quoted fields.

Every recognized metric present in a report is validated, even when it is not
listed in verifier requirements. The report formats share a structural parser;
format declarations do not imply that a particular set of metrics is present.

The TSV bytes do not establish a QUAST producer version. Verification records
therefore do not invent one.

Verifier criteria
-----------------

.. list-table::
   :header-rows: 1

   * - Criterion
     - Formats
     - Type
     - Default
     - Meaning
   * - ``required_metrics``
     - All three report formats
     - List of strings or comma-separated string
     - Empty list
     - Metric labels required to be present.
   * - ``metric``
     - ``bio.quast_summary``
     - String
     - Required
     - Identity used to validate summary matrix values.

Required metric labels are stripped of surrounding whitespace and compared
case-sensitively. Unknown labels may be required explicitly; their values
remain literal text. Duplicate names and empty names are rejected.

An empty list or empty string requires no metrics. A required row containing
only dashes satisfies presence requirements. Unknown criteria are rejected.

Summary metric identities are:

.. list-table::
   :header-rows: 1

   * - Metric
     - Validation
     - Display meaning
   * - ``genome_fraction``
     - Percentage in the range 0–100
     - Genome fraction (%)
   * - ``nga50``
     - Non-negative integer
     - NGA50 (bp)
   * - ``misassemblies``
     - Non-negative integer
     - Misassembly events
   * - ``mismatches_per_100_kbp``
     - Finite, non-negative number
     - Mismatches per 100 kbp

Metric identities are exact and case-sensitive. They are not inferred from
artifact filenames.

Report components
-----------------

Each component selects one artifact by its manifest type. A report may already
contain several assemblies; no dimension axis or multi-artifact expansion is
required.

.. list-table::
   :header-rows: 1

   * - Component ID
     - Accepted formats
     - Output
   * - ``bio.quast_assembly_statistics``
     - ``bio.quast_report``
     - Contig counts, thresholded counts and lengths, largest contig,
       total length, and GC percentage.
   * - ``bio.quast_contiguity``
     - ``bio.quast_report``
     - Supplied N, NG, NA, NGA, L, LG, LA, LGA, and area-under-curve
       summary metrics.
   * - ``bio.quast_alignment``
     - ``bio.quast_report``
     - Reference length and GC, genome fraction, duplication ratio,
       largest alignment, and total aligned length.
   * - ``bio.quast_misassemblies``
     - ``bio.quast_report`` or ``bio.quast_misassemblies_report``
     - Supplied misassembly counts, affected lengths, and supported
       detailed breakdowns.
   * - ``bio.quast_unaligned``
     - ``bio.quast_report`` or ``bio.quast_unaligned_report``
     - Supplied compound or separate unaligned measurements and N counts.
   * - ``bio.quast_mismatches``
     - ``bio.quast_report`` or ``bio.quast_misassemblies_report``
     - Supplied mismatch and indel counts, lengths, size classes, and rates.

Tables have one row per assembly and one column per selected metric.
Supported metric selection retains producer order. Metrics outside a
component's supported selection remain in the artifact but are not displayed
by that component.

Report parameters
-----------------

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``artifact``
     - String containing visible text
     - Required
     - Artifact type declared in the manifest, not the artifact id or path.
   * - ``caption``
     - String containing visible text
     - None
     - Optional escaped explanatory text.
   * - ``max_visible_rows``
     - Strictly positive integer
     - Unrestricted
     - Maximum visible body rows in the enhanced table viewport.
       Booleans are rejected.
   * - ``copy_rows``
     - ``all`` or ``visible``
     - ``all``
     - Copy all matching rows, or only matching rows visible in the viewport.
   * - ``round_digits``
     - Non-negative integer or null
     - Disabled
     - Decimal places for numeric table text. Omit or set to null to
       preserve the original representation. Booleans are rejected.

Unknown parameters are rejected before artifact access.

Report output behavior
----------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Artifact unavailable
     - The component returns an unavailable outcome with the store's
       explanation.
   * - No supported metric rows
     - The component returns an unavailable outcome.
   * - Supported rows contain only dashes
     - The component renders the table successfully and displays a
       no-numeric-values notice.
   * - Some supported rows are absent
     - Only supplied supported rows are displayed. Missing rows are not
       synthesized.
   * - Some cells are unavailable
     - Dashes remain visible without magnitude decoration.
   * - Wrong artifact format
     - A configuration error is raised rather than an unavailable outcome.
   * - Malformed artifact
     - Parsing failures become artifact read errors with the parser failure
       retained as the cause.
   * - Caption
     - Optional author text is escaped and rendered with the component.

Numeric bars
~~~~~~~~~~~~

Bars show magnitude, not a QC judgment:

* Percentage bars use a fixed 0–100 scale.
* Other numeric bars use the largest available value in their column.
* Compound unaligned counts and unknown literal metrics have no bars.
* Zero values remain visible. An all-zero column has no bars.
* Cell text and copied values retain the producer's original representation
  by default. ``round_digits`` optionally formats numeric table text.
* Rounding does not change the values used for bars or heatmap shading.
  Compound counts, unknown literal metrics, and unavailable dashes remain
  unchanged.

Numeric columns containing unavailable values use text sorting because the
core numeric sorter does not support textual null values.

Tables retain all selected rows and columns. Searching, sorting, copying,
scrolling, and printing use workflow-coda's core table enhancements.
By default, copying includes all matching rows and table viewports are
unrestricted. ``max_visible_rows`` restricts the viewport without removing
rows from the HTML; ``copy_rows: visible`` copies only matching rows visible
in the viewport.
Magnitude decoration is omitted in print.

Reference-summary component
---------------------------

``bio.quast_reference_heatmap`` selects one artifact with format
``bio.quast_summary``. It renders a reference-by-assembly HTML table with
presentation-only cell shading.

This is a complete searchable and copyable table, not a Plotly figure.

Reference-summary parameters
----------------------------

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``artifact``
     - String containing visible text
     - Required
     - Manifest artifact type for the summary matrix.
   * - ``metric``
     - Supported summary metric identity
     - Required
     - Determines value validation, displayed units, and shading scale.
   * - ``caption``
     - String containing visible text
     - None
     - Optional escaped explanatory text.
   * - ``max_visible_rows``
     - Strictly positive integer
     - Unrestricted
     - Maximum visible body rows in the enhanced table viewport.
       Booleans are rejected.
   * - ``copy_rows``
     - ``all`` or ``visible``
     - ``all``
     - Copy all matching rows, or only matching rows visible in the viewport.
   * - ``round_digits``
     - Non-negative integer or null
     - Disabled
     - Decimal places for numeric table text. Omit or set to null to
       preserve the original representation. Booleans are rejected.

The component requires ``metric`` directly even if the artifact has a
verification record. Verification and rendering are independent.

Reference-summary output behavior
---------------------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Artifact unavailable
     - The component returns an unavailable outcome.
   * - No reference rows
     - The component returns an unavailable outcome.
   * - All values unavailable
     - The table renders successfully without shading and shows an explicit
       no-numeric-values notice.
   * - Genome fraction
     - Shading uses a fixed 0–100 percentage scale.
   * - Other supported metrics
     - Shading uses the largest available value across the entire matrix,
       not a separate maximum for each assembly.
   * - Missing values
     - Dashes remain visible and unshaded.
   * - Labels and membership
     - Reference labels and assembly membership are preserved as supplied.
   * - Interpretation
     - Shading represents magnitude, not a quality decision.

Evaluation scope and limitations
--------------------------------

Each placement reads exactly one explicitly selected artifact. Components do
not discover neighboring files, merge evaluation scopes, reconcile assembly
membership, or infer reference identity from paths.

Combined-reference, per-reference, and reference-free reports may contain
different assemblies and measurements. Declare and select these artifacts
separately.

Counts, lengths, and rates are not recalculated. Contiguity summary metrics
do not reconstruct complete Nx or aligned-contiguity curves. Full curve plots
are not provided by these components.

Preview
-------

The example includes all seven QUAST components, main and detailed reports,
reference-free input, and four reference-summary metrics.

All preview values are explicitly synthetic demonstration data, not outputs
from a biological QUAST run. The matrices demonstrate zero values,
unavailable values, and an all-unavailable NGA50 result. They do not
reconstruct a multi-reference analysis.

.. raw:: html

   <iframe
     src="../../_static/previews/quast.html"
     title="QUAST component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/quast.html>`_.

:download:`Download source layout.yaml <../../../examples/quast/layout.yaml>`
