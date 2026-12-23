================
FastQC reference
================

Artifact format
---------------

FastQC artifacts use the ``bio.fastqc`` format and contain UTF-8 text in the
FastQC ``fastqc_data.txt`` structure: a ``##FastQC`` version header followed
by module sections, each with a name, a ``pass``, ``warn``, or ``fail``
status, a body, and a ``>>END_MODULE`` terminator.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Aspect
     - Behavior
   * - Structure
     - The version header and module boundaries are checked. Duplicate module
       names, invalid statuses, incomplete sections, and content outside a
       module are rejected.
   * - Recognized modules
     - Headers, row widths, and supported numeric values are validated.
       Additional columns are permitted when the required columns are present.
   * - Unknown modules
     - Retained as opaque content; they do not invalidate an otherwise
       readable report.
   * - Verification
     - The default requires all ten standard modules listed below. The
       ``required_modules`` criterion can select a subset, including an empty
       set.
   * - Result status
     - ``warn`` and ``fail`` are valid FastQC results, not verification
       failures. Verification checks supported structure and completeness,
       not biological quality.

The standard modules, in their report order, are:

#. Basic Statistics
#. Per base sequence quality
#. Per sequence quality scores
#. Per base sequence content
#. Per sequence GC content
#. Per base N content
#. Sequence Length Distribution
#. Sequence Duplication Levels
#. Overrepresented sequences
#. Adapter Content

Every recognized module present in the artifact is validated, including modules
omitted from ``required_modules``. The verifier accepts required module names
from this standard list.

Verifier criteria
-----------------

.. list-table::
   :header-rows: 1

   * - Criterion
     - Type
     - Default
     - Meaning
   * - ``required_modules``
     - List of strings or comma-separated string
     - All ten standard modules
     - Exact standard module names required to be present.

An empty list or empty string requires no modules. Names are case-sensitive;
unknown names, duplicate names, empty names, and unknown criteria are rejected.

Individual-report components
----------------------------

Single-artifact components use the ``bio.fastqc_`` prefix without ``multi_``.
Each selects one artifact whose manifest format is ``bio.fastqc``.

.. list-table::
   :header-rows: 1

   * - Component ID
     - FastQC module
     - Output
   * - ``bio.fastqc_overview``
     - All standard modules
     - Status overview
   * - ``bio.fastqc_basic_statistics``
     - Basic Statistics
     - Table
   * - ``bio.fastqc_per_base_sequence_quality``
     - Per base sequence quality
     - Chart
   * - ``bio.fastqc_per_sequence_quality_scores``
     - Per sequence quality scores
     - Chart
   * - ``bio.fastqc_per_base_sequence_content``
     - Per base sequence content
     - Chart
   * - ``bio.fastqc_per_sequence_gc_content``
     - Per sequence GC content
     - Chart
   * - ``bio.fastqc_per_base_n_content``
     - Per base N content
     - Chart
   * - ``bio.fastqc_sequence_length_distribution``
     - Sequence Length Distribution
     - Chart
   * - ``bio.fastqc_sequence_duplication_levels``
     - Sequence Duplication Levels
     - Chart
   * - ``bio.fastqc_overrepresented_sequences``
     - Overrepresented sequences
     - Table
   * - ``bio.fastqc_adapter_content``
     - Adapter Content
     - Chart

Individual-report parameters
----------------------------

Every component requires ``artifact``: the artifact **type** declared in the
manifest. The artifact's format must be ``bio.fastqc``.

Every component also accepts optional ``caption`` text.

The nine module components other than Basic Statistics accept optional
``include_table`` (boolean, default ``false``). For chart components, ``true``
adds a disclosure containing the module's complete data table. The
Overrepresented Sequences component is table-only; its table is not shown by
default. Basic Statistics always renders its table and rejects
``include_table``. The overview also rejects ``include_table``.

Individual-report output behavior
---------------------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Artifact unavailable
     - The component returns an unavailable outcome with the store's
       explanation.
   * - Module missing
     - Its individual component returns an unavailable outcome. The
       overview instead lists the module as unavailable.
   * - Module present, with no data rows
     - The component renders successfully, shows its reported status,
       and displays an empty-result message. A table header is rendered
       when available and applicable.
   * - FastQC status
     - ``pass``, ``warn``, and ``fail`` are displayed as Pass, Warn, and
       Fail. They are FastQC results, not report-builder errors.
   * - Tables
     - Tables contain the complete supplied module data. Chart tables are
       included only when ``include_table: true``.
   * - Caption
     - Optional visible text is rendered with the component content.

Multi-report components
-----------------------

Multi-artifact components select FastQC artifacts across a dimension axis.
Each selected artifact must have the ``bio.fastqc`` manifest format.

.. list-table::
   :header-rows: 1

   * - Component ID
     - Output
   * - ``bio.fastqc_multi_overview``
     - Standard module statuses and counts, one row per sample
   * - ``bio.fastqc_multi_basic_statistics``
     - General Statistics table with reported status and derived duplication
   * - ``bio.fastqc_multi_per_base_sequence_quality``
     - Reported mean per-base quality lines
   * - ``bio.fastqc_multi_per_sequence_quality_scores``
     - Reported quality-count lines
   * - ``bio.fastqc_multi_per_base_sequence_content``
     - Separate percentage heatmaps for G, A, T, and C
   * - ``bio.fastqc_multi_per_sequence_gc_content``
     - Reported GC-count lines
   * - ``bio.fastqc_multi_per_base_n_content``
     - N-percentage heatmap
   * - ``bio.fastqc_multi_sequence_length_distribution``
     - Reported length-count lines
   * - ``bio.fastqc_multi_sequence_duplication_levels``
     - Separate total and deduplicated percentage heatmaps
   * - ``bio.fastqc_multi_overrepresented_sequences``
     - Combined reported sequence table
   * - ``bio.fastqc_multi_adapter_content``
     - Separate percentage heatmaps for supplied adapter columns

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
     - Explicit selected bindings, in display order.
   * - ``caption``
     - String
     - None
     - Visible explanatory text.
   * - ``include_table``
     - Boolean
     - ``false``
     - Chart components only: include complete reported data tables and
       supplied module metadata.
   * - ``max_visible_rows``
     - Strictly positive integer
     - Unrestricted
     - Maximum visible body rows in each enhanced table viewport.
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

For dimension ``sample``, the artifact template supports:

* ``{sample}`` and ``{sample.token}``: substitute the binding's token.
* ``{sample.value}``: substitute the binding's display value.

Expanded addresses must be valid artifact types and must be unique.
Unsupported placeholders and unresolved braces are rejected.

If ``axis`` is omitted, the manifest must declare the selected dimension.
An explicit axis can select and reorder recorded bindings, but must retain
their recorded value/token pairs. Without a manifest dimension catalog, an
explicit axis supplies the bindings.

The overview, General Statistics, and Overrepresented Sequences components
always render their tables and reject ``include_table``. Chart status tables
remain visible regardless of ``include_table``.

Table policies apply independently to every table in a placement, including
status, metadata, and complete-data tables. Viewport restrictions do not
remove rows from the HTML. Sorting, filtering, copying, scrolling, and printing
use workflow-coda's core table enhancements.

Multi-report output behavior
----------------------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Some artifacts unavailable
     - Available samples still render. Unavailable selected samples remain
       represented in status or availability rows.
   * - All selected artifacts unavailable
     - The component returns an unavailable outcome with explanations.
   * - Required module missing
     - The sample is shown as unavailable for that module. If no selected
       sample carries the module, its component returns an unavailable
       outcome.
   * - Module present, with no data rows
     - Its reported status remains visible with an empty-result message.
       Empty modules do not contribute figure traces.
   * - Malformed artifact
     - Parsing and format errors are not converted into unavailable samples.
   * - Missing bins or adapter columns
     - Remain gaps or blank cells, not zero.
   * - Supplied values
     - No interpolation, rebinning, or normalization is performed.
   * - Optional chart tables
     - ``include_table: true`` preserves complete supplied rows and columns,
       including additional columns, and supplied module metadata.

Status colors and numeric bars
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Pass, Warn, and Fail are FastQC's reported module decisions. Status cells use
the corresponding status icon and semantic background color. Unavailable
cells are neutral.

In General Statistics, numeric bars use one theme series color to show
magnitude, not a QC judgment:

* GC and duplication percentage bars use a fixed 0–100 scale.
* Other numeric bars use the largest available value in their column.
* Sequence-length ranges remain literal text without bars.
* Missing values are displayed as Unavailable without bars.

Duplication percentage is derived as 100 minus FastQC's reported
Total Deduplicated Percentage. The Status column reports the Basic Statistics
module decision; it does not assign individual QC decisions to the numeric
columns.

Additional reported Basic Statistics measures appear in a wide disclosure
table, with one row per selected sample and one column per supplied measure.
Absent measures are displayed as Unavailable.

Line-chart colors indicate reported module status. Percentage heatmaps use
theme series colors for numeric magnitude and a separate semantic status strip.

Preview
-------

The example report includes single-report and multi-report FastQC components
using the bundled example data. Some placements include optional data tables.

The multi-sample tab uses three explicitly labelled demonstration replicas
of the same verified report. They are not independent biological samples:
their measurements and reported statuses are identical, and their curves
overlap. The example also demonstrates restricted table viewports and
visible-row copying.

.. raw:: html

   <iframe
     src="../../_static/previews/fastqc.html"
     title="FastQC component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/fastqc.html>`_.

:download:`Download source layout.yaml <../../../examples/fastqc/layout.yaml>`
