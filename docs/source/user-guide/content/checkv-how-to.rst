=============
CheckV how-to
=============

For format validation and output semantics, see the
:doc:`CheckV reference <../../reference/content/checkv>`.

Prepare and verify a CheckV artifact
------------------------------------

Use the ``quality_summary.tsv`` report produced by CheckV.

From the directory containing the report, run:

.. code-block:: console

   workflow-coda verify manifest.json quality_summary.tsv \
     --id checkv \
     --type your.pipeline.checkv \
     --format bio.checkv_quality_summary \
     --schema-version 1.0 \
     --producer-name "CheckV" \
     --producer-version 1.0

Replace the producer version with the version that produced your report.

Verification checks supported structure, not biological quality. Reported
warnings and Low-quality results do not themselves cause verification failure.

Header-only reports are accepted by default. Require at least one sequence
record by adding:

.. code-block:: console

   --criteria '{"min_rows":1}'

Add single-report components
-----------------------------

Set ``artifact`` to the manifest artifact's **type**, not its id:

.. code-block:: yaml

   - id: bio.checkv_overview
     parameters:
       artifact: your.pipeline.checkv

   - id: bio.checkv_length_by_quality
     parameters:
       artifact: your.pipeline.checkv
       kind: box
       group_by: checkv_quality
       length_field: contig_length

   - id: bio.checkv_completeness_contamination
     parameters:
       artifact: your.pipeline.checkv
       group_by: provirus
       include_table: true

   - id: bio.checkv_quality_summary
     parameters:
       artifact: your.pipeline.checkv

Length charts have no source-table disclosure. Use the quality-summary
component when readers need complete source results.

Compare multiple samples
------------------------

Verify each sample's report separately using a common artifact-type pattern,
such as:

* ``your.pipeline.checkv.sample-a``
* ``your.pipeline.checkv.sample-b``

Each artifact must use the ``bio.checkv_quality_summary`` format.

Add a dimension catalog to the manifest:

.. code-block:: yaml

   dimensions:
     sample:
       - value: Sample A
         token: sample-a
       - value: Sample B
         token: sample-b

This is a manifest fragment. Retain the verified artifact declarations and
other required manifest fields.

Add cohort placements:

.. code-block:: yaml

   - id: bio.checkv_multi_overview
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample

   - id: bio.checkv_multi_completeness_methods
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample

   - id: bio.checkv_multi_quality_summary
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample

The placeholder expands to each binding's token. Display labels come from
the corresponding values.

Select or reorder samples
-------------------------

Supply ``axis`` to select a subset or change binding order:

.. code-block:: yaml

   - id: bio.checkv_multi_overview
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample
       axis:
         - value: Sample B
           token: sample-b
         - value: Sample A
           token: sample-a

Recorded value/token pairs must be retained exactly. If the manifest does
not declare the dimension, supply an explicit axis.

Pool length distributions
--------------------------

Add ``dimension`` to the existing length component:

.. code-block:: yaml

   - id: bio.checkv_length_by_quality
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample
       kind: violin
       group_by: provirus
       length_field: contig_length
       caption: Pooled contig lengths grouped by reported provirus status.

Sample identity remains in observation hover. Samples are not additional
visual groups; all selected records contribute to the requested grouping.

To display only available proviral lengths, use:

.. code-block:: yaml

   - id: bio.checkv_length_by_quality
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample
       kind: box
       group_by: checkv_quality
       length_field: proviral_length

Unavailable proviral lengths do not become zero.

Pool completeness and contamination
-----------------------------------

Use the existing scatter component with dimension selection:

.. code-block:: yaml

   - id: bio.checkv_completeness_contamination
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample
       group_by: provirus
       include_table: true
       max_visible_rows: 12
       copy_rows: all

Colors represent reported CheckV quality; marker symbols distinguish
reported provirus status. Hover identifies the source sample.

Only records with available coordinates contribute points. The complete-source
disclosure retains all selected source records, including those not plotted.
Identical coordinates overlap without jitter.

Control source-table presentation
----------------------------------

.. code-block:: yaml

   - id: bio.checkv_multi_quality_summary
     parameters:
       artifact: "your.pipeline.checkv.{sample.token}"
       dimension: sample
       max_visible_rows: 20
       copy_rows: visible
       caption: Complete selected CheckV records, identified by sample.

All records remain in the HTML. ``max_visible_rows`` limits the enhanced
viewport, not the underlying data.

``copy_rows: visible`` copies matching rows visible in the viewport.
The default, ``copy_rows: all``, copies all matching rows.

Where numeric rounding is desired, set ``round_digits`` on a table-bearing
placement. Omit it to preserve original numeric representations. Rounding
does not change plotted values or magnitude-bar widths.

Interpret the comparison
------------------------

Per-sample stacked bars show percentages within each sample. Cohort KPI
totals count all included records, not unique contig identifiers.

Repeated contig identifiers across samples remain separate records.
If the same report is selected more than once, its records contribute once
per selected binding.

Missing artifacts are identified in a concise omission notice. Valid
header-only artifacts remain included but contribute zero records.
Malformed reports are errors, not missing samples.

No component recomputes CheckV quality assignments, invents missing
measurements, or assigns new QC thresholds.
