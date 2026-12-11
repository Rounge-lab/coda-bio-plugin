============
fastp how-to
============

This page covers common tasks for using fastp components. For complete
parameter and output details, see the
:doc:`fastp reference <../../reference/content/fastp>`.

Prepare and verify a fastp artifact
-----------------------------------

Use the JSON report produced by fastp, commonly named ``fastp.json``.

From the directory containing the report, run:

.. code-block:: console

   workflow-coda verify manifest.json fastp.json \
     --id fastp \
     --type your.pipeline.fastp \
     --format bio.fastp \
     --schema-version 1.0 \
     --producer-name "fastp" \
     --producer-version 1.0

Replace the producer version with the version used to produce your artifact.

Successful verification creates a complete artifact declaration in
``manifest.json``. The artifact format must be ``bio.fastp``. The artifact
type, ``your.pipeline.fastp`` in this example, is the value used by component
placements to select the artifact.

Add fastp components to a layout
--------------------------------

Add placements to a tab's ``components`` list:

.. code-block:: yaml

   schema_version: "0.5.0"
   title: Sequencing report
   tabs:
     - title: fastp
       components:
         - id: bio.fastp_overview
           parameters:
             artifact: your.pipeline.fastp

         - id: bio.fastp_filtering_result
           parameters:
             artifact: your.pipeline.fastp

         - id: bio.fastp_adapter_cutting
           parameters:
             artifact: your.pipeline.fastp

Set ``artifact`` to the manifest artifact's **type**, not its id.

The available component IDs are listed in the
:doc:`fastp reference <../../reference/content/fastp>`.

Select individual-report read curves
------------------------------------

Individual-report quality and content curve components require a
``section`` parameter:

.. code-block:: yaml

   - id: bio.fastp_quality_curves
     parameters:
       artifact: your.pipeline.fastp
       section: read1_before_filtering

   - id: bio.fastp_content_curves
     parameters:
       artifact: your.pipeline.fastp
       section: read1_after_filtering

For paired-end reports, select ``read2_before_filtering`` or
``read2_after_filtering`` to display read 2.

To compare before and after filtering, place the same component more than
once with different section values.

Show a chart's data table
-------------------------

All four chart components accept ``include_table: true``:

.. code-block:: yaml

   - id: bio.fastp_insert_size
     parameters:
       artifact: your.pipeline.fastp
       include_table: true

   - id: bio.fastp_quality_curves
     parameters:
       artifact: your.pipeline.fastp
       section: read1_after_filtering
       include_table: true

The disclosure contains all chart bins or cycles. Tables can increase report
size, so include them where readers need the underlying values.

The overview and adapter-cutting components display their normal tables
without this parameter. They reject ``include_table``, as does duplication.

Add explanatory captions
-------------------------

Every component accepts optional visible caption text:

.. code-block:: yaml

   - id: bio.fastp_duplication
     parameters:
       artifact: your.pipeline.fastp
       caption: Duplication rate reported by fastp for this sample.

Captions are escaped as text rather than interpreted as HTML.

Compare multiple fastp samples
------------------------------

Declare each sample's fastp report as a separate artifact with the
``bio.fastp`` format. Use artifact types following a common naming pattern,
for example:

* ``your.pipeline.fastp.sample-a``
* ``your.pipeline.fastp.sample-b``

Multi-report components read these individual artifacts; they do not require
a combined fastp report.

Declare a dimension catalog in the manifest:

.. code-block:: yaml

   dimensions:
     sample:
       - value: Sample A
         token: sample-a
       - value: Sample B
         token: sample-b

This is a manifest fragment, not a complete manifest. Retain the verified
artifact declarations and other required fields.

Add multi-report placements to the layout:

.. code-block:: yaml

   - id: bio.fastp_multi_overview
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample

   - id: bio.fastp_multi_filtering_result
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample

   - id: bio.fastp_multi_duplication
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample

   - id: bio.fastp_multi_insert_size
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample

   - id: bio.fastp_multi_adapter_cutting
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample

The placeholder expands to each recorded token. Display labels come from
the corresponding values. Expanded addresses select artifacts by type,
not by id.

Select or reorder samples
~~~~~~~~~~~~~~~~~~~~~~~~~

By default, components use the manifest dimension's complete axis in recorded
order. Supply ``axis`` to select a subset or change the order:

.. code-block:: yaml

   - id: bio.fastp_multi_overview
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       axis:
         - value: Sample B
           token: sample-b
         - value: Sample A
           token: sample-a

Recorded value/token pairs must be retained exactly. If the manifest has no
catalog for the selected dimension, an explicit axis is required.

Compare quality for both reads
------------------------------

Use ``stage`` to select R1 and R2 together:

.. code-block:: yaml

   - id: bio.fastp_multi_quality_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       stage: before_filtering

   - id: bio.fastp_multi_quality_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       stage: after_filtering

Mean quality is shown by default, with a separate panel for each read with
supplied cycles. Sample colors remain consistent across panels. Missing R2
sections do not prevent R1 from rendering.

Omitting both ``stage`` and ``section`` defaults to ``before_filtering``.

Add nucleotide-specific quality panels
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Enable A, T, C, and G quality panels alongside mean quality:

.. code-block:: yaml

   - id: bio.fastp_multi_quality_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       stage: after_filtering
       include_per_base: true

``include_per_base`` defaults to ``false`` and is accepted only by the
multi-report quality component. It is a layout setting, not an interactive
viewer toggle.

With both reads supplying cycles, the default produces two mean-quality
panels. Enabling nucleotide-specific quality produces ten panels: mean,
A, T, C, and G for each read.

Select only one read
~~~~~~~~~~~~~~~~~~~~

Use ``section`` instead of ``stage`` for explicit single-read selection:

.. code-block:: yaml

   - id: bio.fastp_multi_quality_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       section: read2_after_filtering

Both multi-report curve components accept explicit ``section`` selection.
Do not specify ``section`` and ``stage`` together.

Compare R1 and R2 content in shared heatmaps
--------------------------------------------

Use the multi-report content component with stage selection:

.. code-block:: yaml

   - id: bio.fastp_multi_content_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       stage: before_filtering
       include_table: true

The component produces six percentage heatmaps: A, T, C, G, N, and GC.
Each heatmap contains adjacent read rows within each sample:

.. code-block:: text

   Sample A — R1
   Sample A — R2
   Sample B — R1
   Sample B — R2

This arrangement supports direct comparisons between reads and across
samples. Missing read sections and curve tails remain blank. A read absent
from every selected sample is omitted.

All heatmaps use fixed 0–100 scales. GC overlaps C and G; the series are
not stacked.

Set ``stage: after_filtering`` to compare the after-filtering sections.

Show complete multi-report chart data
-------------------------------------

The four multi-report chart components accept ``include_table: true``:

* ``bio.fastp_multi_filtering_result``
* ``bio.fastp_multi_insert_size``
* ``bio.fastp_multi_quality_curves``
* ``bio.fastp_multi_content_curves``

For example:

.. code-block:: yaml

   - id: bio.fastp_multi_filtering_result
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       include_table: true
       max_visible_rows: 12
       copy_rows: all

Filtering availability metadata and complete outcome counts appear in a
collapsed disclosure below the plot. Set ``include_table: false`` or omit
the parameter to render no filtering table.

For quality and content curves, read metadata remains visible independently
of ``include_table``. Insert-size metadata also remains visible. Complete
quality tables retain all supported quality columns even when only mean
quality is plotted.

The multi-report overview, duplication, and adapter-cutting components always
render their normal tables and reject ``include_table``.

Control table viewports and copying
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

All multi-report components accept table viewport and copy policies:

.. code-block:: yaml

   - id: bio.fastp_multi_content_curves
     parameters:
       artifact: "your.pipeline.fastp.{sample.token}"
       dimension: sample
       stage: after_filtering
       include_table: true
       max_visible_rows: 12
       copy_rows: visible

Each table independently displays up to 12 body rows in its enhanced
viewport. All supplied rows remain in the report HTML.

``copy_rows: visible`` copies matching rows visible in the current viewport.
The default, ``copy_rows: all``, copies all matching rows. Omit
``max_visible_rows`` for unrestricted viewports.

Interpret multi-report comparisons
-----------------------------------

Quality scores and counts remain producer-supplied. The plugin does not
normalize counts across samples, reconcile filtering outcomes with summary
totals, or assign QC decisions.

Quality line colors identify samples. Filtering colors identify outcomes.
Content heatmap colors and numeric table bars indicate magnitude, not
biological quality.

Missing artifacts and sections are identified explicitly. Missing histogram
bins and cycles remain gaps rather than becoming zero. An omitted optional
too-long filtering count remains distinct from a reported zero.

Use the underlying tables when exact supplied values or metadata are needed.
