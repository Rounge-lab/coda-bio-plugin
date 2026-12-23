================
CheckV reference
================

Artifact format
---------------

CheckV artifacts use the ``bio.checkv_quality_summary`` format and contain
a UTF-8 ``quality_summary.tsv`` report produced by CheckV.

The plugin preserves original column order, row order, and cell text.
Recognized numeric fields are additionally parsed for validation and figures.
It does not recompute CheckV quality assignments or biological measurements.

Required columns are:

* ``contig_id``
* ``contig_length``
* ``provirus``
* ``proviral_length``
* ``gene_count``
* ``viral_genes``
* ``host_genes``
* ``checkv_quality``
* ``miuvig_quality``
* ``completeness``
* ``completeness_method``
* ``contamination``
* ``kmer_freq``
* ``warnings``

Additional columns are permitted and retained. Required columns may appear
in a different order.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Aspect
     - Behavior
   * - Header
     - Empty names, duplicate names, and missing required columns are rejected.
   * - Rows
     - Row widths must match the header. Blank lines are ignored.
       Trailing empty fields are preserved.
   * - Identifiers
     - Contig identifiers must contain visible text and be unique within
       each artifact.
   * - Integer fields
     - Lengths and gene counts must use non-negative integer representations.
       Contig and available proviral lengths must be positive.
   * - Other numeric fields
     - Values must be finite and non-negative. Completeness and contamination
       must not exceed 100, with a tolerance of 0.00000001.
   * - Missing numeric values
     - Literal ``NA`` is accepted for proviral length, completeness,
       contamination, and k-mer frequency.
   * - Provirus
     - Must be ``Yes`` or ``No``. ``Yes`` requires a proviral length no greater
       than contig length; ``No`` requires proviral length to be ``NA``.
   * - Gene counts
     - Viral genes plus host genes must not exceed total gene count.
   * - Quality labels
     - CheckV quality must be Complete, High-quality, Medium-quality,
       Low-quality, or Not-determined. MIUViG quality must be Complete,
       High-quality, or Genome-fragment.
   * - Completeness method
     - Must contain visible text, including literal ``NA``.
       Other reported method labels are retained without interpretation.
   * - Header-only report
     - Valid empty result.
   * - Biological quality
     - Low-quality and Not-determined results, and reported warnings,
       do not themselves cause verification failure.

Verifier criteria
-----------------

.. list-table::
   :header-rows: 1

   * - Criterion
     - Type
     - Default
     - Meaning
   * - ``min_rows``
     - Non-negative integer or digit string
     - ``0``
     - Minimum number of sequence records required.

Booleans, negative values, fractional values, and unknown criteria are
rejected. The default permits header-only reports.

Verification records include the row count, minimum checked, number of
available completeness values, number of rows with non-blank warnings,
and additional column names.

Component selection
-------------------

Single-artifact placements select an artifact by its manifest **type**, not
its id. The manifest format must be ``bio.checkv_quality_summary``.

The overview component, ``bio.checkv_overview``, summarizes one report with
five KPI tiles. The source-results component,
``bio.checkv_quality_summary``, displays the complete report table.

The two distribution components can select either one report or a cohort:

.. list-table::
   :header-rows: 1

   * - Component ID
     - Single-artifact output
     - Output with ``dimension``
   * - ``bio.checkv_length_by_quality``
     - Length distributions from one report
     - Pooled length distributions from selected reports
   * - ``bio.checkv_completeness_contamination``
     - Reported completeness versus contamination
     - Pooled reported coordinates with sample identity in hover

Dedicated multi-report components
---------------------------------

These components require dimension-based selection and read separate
CheckV reports, not a combined artifact.

.. list-table::
   :header-rows: 1

   * - Component ID
     - Output
   * - ``bio.checkv_multi_overview``
     - Cohort KPI totals, per-sample quality counts, and horizontal
       stacked quality-percentage bars
   * - ``bio.checkv_multi_completeness_methods``
     - Per-sample reported method counts and horizontal stacked
       method-percentage bars
   * - ``bio.checkv_multi_quality_summary``
     - Complete combined source records with sample identity

Dimension selection
-------------------

Set ``artifact`` to an artifact-type template and ``dimension`` to the
selected dimension name:

.. code-block:: yaml

   artifact: "your.pipeline.checkv.{sample.token}"
   dimension: sample

For dimension ``sample``, supported placeholders are:

* ``{sample}`` and ``{sample.token}``: substitute the binding's token.
* ``{sample.value}``: substitute the binding's display value.

Expanded addresses must be valid, unique artifact types. Unsupported
placeholders and unresolved braces are rejected.

If ``axis`` is omitted, the manifest must declare the selected dimension.
An explicit, non-empty axis selects and reorders bindings while retaining
their recorded value/token pairs. Without a manifest dimension catalog,
an explicit axis supplies the bindings.

The pooled distribution components use single-artifact selection when
``dimension`` is omitted. Supplying ``axis`` without ``dimension`` is invalid.

Captions and table policies
---------------------------

Components accept optional ``caption`` text containing visible characters.
Captions are escaped rather than interpreted as HTML.

Where table policies are supported:

.. list-table::
   :header-rows: 1

   * - Parameter
     - Default
     - Meaning
   * - ``max_visible_rows``
     - Unrestricted
     - Strictly positive integer limiting visible body rows in each
       enhanced table viewport. Booleans are rejected.
   * - ``copy_rows``
     - ``all``
     - ``all`` copies all matching rows; ``visible`` copies matching
       rows visible in the viewport.
   * - ``round_digits``
     - Disabled
     - Non-negative integer controlling numeric table text.
       Omit or use null to preserve the original representation.
       Booleans are rejected.

Viewport limits do not remove source rows from the HTML. Tables use
workflow-coda's core sorting, filtering, copying, scrolling, and printing
enhancements.

Rounding is presentation-only: it does not change plotted measurements
or magnitude-bar widths.

Length distributions
--------------------

``bio.checkv_length_by_quality`` accepts:

* ``kind``: ``box`` or ``violin``.
* ``group_by``: ``checkv_quality``, ``provirus``, or ``none``.
* ``length_field``: ``contig_length`` or ``proviral_length``.

Available proviral lengths contribute when ``length_field`` is
``proviral_length``; unavailable values are omitted.

For dimension-based placements, observations are pooled across selected
reports. Sample identity remains in hover, but does not introduce additional
visual groups. Each source row contributes separately, including repeated
contig identifiers from different artifacts.

This component has no source-table disclosure and rejects ``include_table``
and table viewport settings. Use the dedicated quality-summary component
for complete source records.

Completeness versus contamination
----------------------------------

``bio.checkv_completeness_contamination`` displays reported coordinates.
Records lacking a required coordinate do not contribute points.

Color represents reported CheckV quality. With ``group_by: provirus``,
marker symbols distinguish reported provirus status.

For dimension-based placements, hover retains sample identity. Identical
coordinates overlap; measurements are not jittered.

Set ``include_table: true`` to add a collapsed complete-source disclosure.
The disclosure retains source records that do not contribute plotted points.

Multi-report interpretation
---------------------------

Quality and method percentage bars use each available sample's sequence
count as their denominator. Missing completeness methods form a separate
category rather than disappearing from the denominator.

Cohort KPI totals count records across all included artifacts; they are
not deduplicated by contig identifier or artifact file path. Reusing the
same report for multiple bindings therefore increases aggregate totals.

Quality colors represent CheckV's reported categories. The Total sequences
column uses the first theme series color to indicate magnitude, not failure.

Combined source tables preserve selected binding order, then original
row order within each artifact. Additional columns are retained; a column
absent from one artifact is identified as not supplied.

Output behavior
---------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Some selected artifacts unavailable
     - Available reports render. A concise notice identifies omitted samples;
       no availability table is added.
   * - All selected artifacts unavailable
     - The component returns an unavailable outcome with explanations.
   * - Header-only artifact
     - Remains an included, valid empty result. It contributes zero records
       and no percentage bar or distribution observations.
   * - No usable observations
     - An empty-result notice renders without a Plotly figure.
   * - Malformed artifact or wrong format
     - Reading or validation raises an error rather than silently treating
       the sample as unavailable.
   * - Duplicate contig IDs across artifacts
     - Remain separate sample-labelled records.
   * - Missing numeric data
     - Does not become zero and does not contribute fabricated observations.

Figures include presentation-only light/dark theme updates.

Preview
-------

The multi-sample preview uses three explicitly labelled demonstration
replicas referencing the same verified CheckV report. They are not
independent biological samples or outputs from additional CheckV runs.

Each replica contains 195 records. Selecting all three therefore produces
585 sequence records, 576 available completeness values, and 111 warning
records. Per-sample percentage bars are identical, and pooled scatter
coordinates overlap.

A separate placement selects replicas C and A in that order. Its aggregate
sequence count is 390.

The preview also demonstrates restricted table viewports, complete-source
copying, pooled length distributions, and scatter source disclosure.

.. raw:: html

   <iframe
     src="../../_static/previews/checkv.html"
     title="CheckV component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/checkv.html>`_.

:download:`Download source layout.yaml <../../../examples/checkv/layout.yaml>`
