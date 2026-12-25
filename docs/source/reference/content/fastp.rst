===============
fastp reference
===============

Artifact format
---------------

fastp artifacts use the ``bio.fastp`` format and contain a UTF-8 JSON
document produced by fastp.

The plugin validates supported fields in recognized sections. Unknown fields
are ignored for forward compatibility. Structural parsing permits absent
top-level sections; verification additionally checks the completeness required
by its configured criteria.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Aspect
     - Behavior
   * - Counts
     - Supported counts must be non-negative integers. Booleans are rejected.
   * - Rates and content
     - Supported fractions must be finite numbers between zero and one.
   * - Quality curves
     - Supported quality scores must be finite, non-negative numbers.
   * - Curve lengths
     - Every supported curve must contain exactly ``total_cycles`` values.
   * - Insert-size histogram
     - Histogram counts must be non-negative integers. Empty arrays are
       permitted by structural parsing.
   * - Unknown fields
     - Ignored for forward compatibility.
   * - Overrepresented sequences
     - The field must be an object when present. Entry contents remain opaque
       and are not displayed by the components.
   * - Biological quality
     - Components display reported values without assigning QC statuses or
       inventing thresholds.

Recognized top-level sections are:

* ``summary``
* ``filtering_result``
* ``duplication``
* ``insert_size``
* ``adapter_cutting``
* ``read1_before_filtering``
* ``read2_before_filtering``
* ``read1_after_filtering``
* ``read2_after_filtering``
* ``command``

Every recognized section present in the artifact is structurally validated,
including sections that no component placement uses.

Individual-report components
----------------------------

Each component requires an artifact whose manifest format is ``bio.fastp``.

.. list-table::
   :header-rows: 1

   * - Component ID
     - Required section
     - Output
   * - ``bio.fastp_overview``
     - ``summary``
     - Before/after metrics table and reported version/sequencing metadata
   * - ``bio.fastp_filtering_result``
     - ``filtering_result``
     - Filtering-outcome count chart
   * - ``bio.fastp_duplication``
     - ``duplication``
     - Reported duplication percentage
   * - ``bio.fastp_insert_size``
     - ``insert_size``
     - Histogram, reported peak, and unknown count
   * - ``bio.fastp_adapter_cutting``
     - ``adapter_cutting``
     - Trimming totals, adapter sequences, and adapter-count tables
   * - ``bio.fastp_quality_curves``
     - Selected read section
     - Per-cycle A, T, C, G, and mean quality curves
   * - ``bio.fastp_content_curves``
     - Selected read section
     - Per-cycle A, T, C, G, N, and GC content curves

Individual-report parameters
----------------------------

Every component requires ``artifact``: the artifact **type** declared in the
manifest, not its artifact id. Its manifest format must be ``bio.fastp``.

Every component accepts optional ``caption`` text. Captions must contain
visible text and are escaped when rendered.

The four chart components accept ``include_table`` (boolean, default
``false``). Setting it to ``true`` adds a disclosure containing the complete
chart data table.

The overview, duplication, and adapter-cutting components reject
``include_table``. Their normal output already determines whether tables
are displayed.

Both curve components require ``section``. Its value must be one of:

* ``read1_before_filtering``
* ``read2_before_filtering``
* ``read1_after_filtering``
* ``read2_after_filtering``

Other components reject ``section``. Unknown parameters and invalid parameter
values are rejected before artifact data is accessed.

Individual-report output behavior
---------------------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Artifact unavailable
     - The component returns an unavailable outcome with the store's
       explanation.
   * - Required section missing
     - The component returns an unavailable outcome.
   * - Read section with zero cycles
     - The component renders an empty-result notice without loading Plotly.
       Its data-table header is included when requested.
   * - Empty insert-size histogram
     - The component renders an empty-result notice and retains the reported
       peak and unknown count. No Plotly import is required.
   * - Zero filtering counts
     - Supplied outcomes are retained and charted, including zero values.
   * - Optional too-long count
     - Omitted when absent; retained when supplied as zero.
   * - Adapter-count mapping absent
     - Displayed as not reported.
   * - Adapter-count mapping present but empty
     - Displayed as containing no reported entries.
   * - Invalid artifact data
     - Reading or validation raises an artifact-read error rather than
       reporting a missing section.
   * - Tables
     - All supplied chart bins or cycles are retained. Adapter-count tables
       retain all supplied entries.

Individual-report chart interpretation
--------------------------------------

Quality scores are displayed as supplied, without an arbitrary upper ceiling
or QC threshold bands. Cycles are numbered starting at one.

Content fractions are converted to percentages. GC overlaps the C and G
series; the lines are not stacked.

Insert-size histogram indices are used as insert sizes, starting at zero.
Zero-count bins are retained. The reported unknown count is displayed
separately and is never added as a histogram bin.

Filtering outcomes display reported counts, without deriving cross-section
totals or QC judgments. Duplication displays the rate reported by fastp,
not a plugin-assigned quality status.

Charts initialize with light-mode styling and include presentation-only
light/dark theme updates.

Multi-report components
-----------------------

Multi-artifact components select fastp reports across a dimension axis.
Each selected artifact must have the ``bio.fastp`` manifest format.
They read individual reports, not a combined fastp artifact.

.. list-table::
   :header-rows: 1

   * - Component ID
     - Required section
     - Output
   * - ``bio.fastp_multi_overview``
     - ``summary``
     - Before/after summary table with additional reported measurements
   * - ``bio.fastp_multi_filtering_result``
     - ``filtering_result``
     - Absolute filtering counts stacked by outcome for each sample
   * - ``bio.fastp_multi_duplication``
     - ``duplication``
     - Reported duplication percentages and availability
   * - ``bio.fastp_multi_insert_size``
     - ``insert_size``
     - Histogram comparison with reported peaks, unknown counts, and
       availability
   * - ``bio.fastp_multi_adapter_cutting``
     - ``adapter_cutting``
     - Trimming totals and disclosures for adapter sequences and counts
   * - ``bio.fastp_multi_quality_curves``
     - Selected read sections
     - Mean-quality panels for each available read, optionally with
       nucleotide-specific quality panels
   * - ``bio.fastp_multi_content_curves``
     - Selected read sections
     - Six percentage heatmaps with adjacent R1/R2 rows within each sample

Multi-report parameters
-----------------------

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``artifact``
     - String
     - Required
     - Artifact-type template containing a placeholder for the selected
       dimension.
   * - ``dimension``
     - String
     - Required
     - Lowercase dimension name, such as ``sample``.
   * - ``axis``
     - Non-empty list of value/token mappings
     - Manifest dimension axis
     - Selected bindings, in display order.
   * - ``caption``
     - String
     - None
     - Visible explanatory text, escaped when rendered.
   * - ``include_table``
     - Boolean
     - ``false``
     - Chart components only: include a collapsed disclosure below the plot
       containing complete reported data.
   * - ``max_visible_rows``
     - Strictly positive integer
     - Unrestricted
     - Maximum visible body rows in each enhanced table viewport.
       Booleans are rejected.
   * - ``copy_rows``
     - ``all`` or ``visible``
     - ``all``
     - Copy all matching rows, or only matching rows visible in the viewport.
   * - ``stage``
     - ``before_filtering`` or ``after_filtering``
     - ``before_filtering``
     - Curve components only: select R1 and R2 sections for the filtering
       stage, where available.
   * - ``section``
     - String
     - None
     - Curve components only: select one explicit read section instead of
       using paired-read stage selection.
   * - ``include_per_base``
     - Boolean
     - ``false``
     - Multi-report quality curves only: add A, T, C, and G quality panels
       alongside mean quality.
   * - ``round_digits``
     - Non-negative integer or null
     - Disabled
     - Decimal places for numeric table text. Omit or set to null to
       preserve the original representation. Booleans are rejected.

For dimension ``sample``, the artifact template supports:

* ``{sample}`` and ``{sample.token}``: substitute the binding's token.
* ``{sample.value}``: substitute the binding's display value.

Expanded addresses must be valid artifact types and must be unique.
Unsupported placeholders and unresolved braces are rejected.

If ``axis`` is omitted, the manifest must declare the selected dimension.
An explicit axis can select and reorder recorded bindings, but must retain
their recorded value/token pairs. Without a manifest dimension catalog, an
explicit axis supplies the bindings.

The overview, duplication, and adapter-cutting components always render
their normal tables and reject ``include_table``.

Table policies apply independently to every table in a placement, including
metadata and complete-data tables. Viewport restrictions do not remove rows
from the HTML. Tables use workflow-coda's core enhancements for sorting,
filtering, copying, scrolling, and printing.

Read selection
~~~~~~~~~~~~~~

For both multi-report curve components, omitting ``section`` and ``stage``
selects ``read1_before_filtering`` and ``read2_before_filtering``.

Set ``stage: after_filtering`` to select ``read1_after_filtering`` and
``read2_after_filtering`` instead.

To select one read explicitly, set ``section`` to one of:

* ``read1_before_filtering``
* ``read2_before_filtering``
* ``read1_after_filtering``
* ``read2_after_filtering``

``section`` and ``stage`` are mutually exclusive. Explicit null values are
invalid; omit the parameter to use its default.

Other components reject both read-selection parameters. Content curves and
non-curve components reject ``include_per_base``. Unknown parameters and
invalid values are rejected before artifact data is accessed.

``include_per_base`` is a layout-author option, not an interactive viewer
toggle. It controls nucleotide-specific quality panels, not whether mean
quality is plotted per cycle.

Multi-report output behavior
----------------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Some artifacts unavailable
     - Available samples still render. Unavailable selected samples remain
       represented in availability tables and, where applicable, blank
       heatmap rows.
   * - Required section missing for some samples
     - Those samples remain represented as unavailable for the section.
   * - No sample carries a required section
     - The component returns an unavailable outcome with explanations.
   * - R2 missing
     - Available R1 sections still render. When R2 is reported by another
       selected sample, the missing sample remains represented in R2
       availability metadata and blank R2 content rows.
   * - Read sections present but all have zero cycles
     - Metadata and an empty-result notice render without a Plotly figure.
       Complete-data tables are included when requested.
   * - Some read sections have zero cycles
     - They do not contribute quality traces and remain blank in content
       heatmaps that contain supplied cycles.
   * - Empty insert-size histogram
     - Reported peak, unknown count, and availability remain visible.
       Empty histograms do not contribute traces.
   * - Zero filtering counts
     - Supplied zero outcomes remain in the chart and complete-data table.
   * - Optional too-long count absent
     - Remains not reported, rather than becoming zero.
   * - Malformed artifact
     - Parsing and format errors are not converted into unavailable samples.
       Every recognized section present in the artifact is validated.
   * - Missing histogram or curve tails
     - Remain gaps or blank cells, not zero.
   * - Optional chart tables
     - ``include_table: true`` retains complete reported bins or cycles.
       Quality tables retain all supported quality columns even when the
       plot shows mean quality only.

For multi-report filtering results, ``include_table: true`` places both
availability metadata and complete outcome counts in a collapsed disclosure
below the plot. With ``include_table: false``, neither table is rendered.

Read metadata tables for quality and content curves, and insert-size metadata
tables, remain visible independently of ``include_table``.

Multi-report chart interpretation
---------------------------------

Quality curves
~~~~~~~~~~~~~~

Mean quality is shown by default in a separate panel for each read with
supplied cycles. Setting ``include_per_base: true`` adds separate A, T, C,
and G quality panels for each read.

Sample colors are consistent across read and nucleotide panels. Legend
groups control the same sample across the figure. All displayed panels share
a quality range based on the supplied values. Missing cycles remain gaps;
no interpolation or QC thresholds are applied.

Content heatmaps
~~~~~~~~~~~~~~~~

Content curves use six heatmaps: A, T, C, G, N, and GC. R1 and R2 appear in
the same heatmap, with adjacent read rows within each sample, so readers can
compare both reads and differences across samples.

All heatmaps use fixed 0–100 percentage scales. GC overlaps C and G; the
series are not stacked. Missing read sections and cycles remain blank.
A read absent from every selected sample is omitted from the component.

Filtering and insert size
~~~~~~~~~~~~~~~~~~~~~~~~~

Filtering bars show absolute reported counts, stacked by outcome. Colors
identify outcomes, not QC decisions. Counts are not normalized or reconciled
with summary totals.

Insert-size lines use the supplied histogram indices, starting at zero.
Zero bins are retained; bins beyond a supplied histogram remain gaps.
Unknown counts are displayed separately and are not plotted as histogram
bins.

Numeric table bars
~~~~~~~~~~~~~~~~~~

Numeric bars indicate magnitude, not biological quality:

* Summary percentage and duplication bars use fixed 0–100 scales.
* Other numeric bars use the largest available value in their column.
* Unavailable values have no magnitude bar.

No multi-report component assigns a QC status or reconstructs measurements
from other sections. Figures include presentation-only light/dark theme
updates.

Preview
-------

The example report includes all seven individual-report and all seven
multi-report fastp components. The individual-report tabs use the unchanged
bundled JSON artifact and show Read 1 curves before and after filtering.

Multi-report tabs use three explicitly labelled synthetic variants of that
artifact. They demonstrate different quality scores and curve lengths,
filtering outcomes, shifted insert-size histograms, omitted optional counts,
and unavailable sections. These are presentation fixtures, not independent
biological samples or outputs from additional fastp runs. Modified summary
metrics are illustrative and are not fully recomputed from the other data.

The default multi-report quality placements show mean quality for available
reads. A separate tab enables nucleotide-specific quality panels. Content
heatmaps combine adjacent R1/R2 rows within each sample. Variant C omits R2;
its rows remain blank where other samples supply R2.

Chart placements include collapsed complete-data disclosures. The example
also demonstrates restricted table viewports and visible-row copying.
Each generated synthetic artifact is verified before the preview is built.

.. raw:: html

   <iframe
     src="../../_static/previews/fastp.html"
     title="fastp component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/fastp.html>`_.

:download:`Download source layout.yaml <../../../examples/fastp/layout.yaml>`
