FastQC how-to
=============

This page covers common tasks for using the FastQC plugin. For complete
parameter and output details, see the
:doc:`FastQC reference <../../reference/content/fastqc>`.

Prepare and verify a FastQC artifact
------------------------------------

FastQC produces an archive of result files ``{sample_name}_fastqc.zip``. This
archive contains the artifact file recognized by ``coda-bio`` named
``fastqc_data.txt``. Extract the archive and use ``workflow-coda`` to generate
a manifest file for the artifact:

From the directory containing ``fastqc_data.txt``, run:

.. code-block:: console

   workflow-coda verify manifest.json fastqc_data.txt \
     --id fastqc \
     --type your.pipeline.fastqc \
     --format bio.fastqc \
     --schema-version 1.0 \
     --producer-name "FastQC" \
     --producer-version 1.0

This creates ``manifest.json`` with a complete artifact declaration, provided
the ``fastqc_data.txt`` file was intact.  The artifact format must be
``bio.fastqc``. The artifact type, ``your.pipeline.fastqc`` in this example, is
the value your layout declaration should use to select the artifact.

By default, verification requires all ten standard FastQC modules. To require
a subset instead, pass the verifier criteria as JSON with ``--criteria``:

.. code-block:: console

   workflow-coda verify manifest.json fastqc_data.txt \
     --id fastqc \
     --type your.pipeline.fastqc \
     --format bio.fastqc \
     --schema-version 1.0 \
     --producer-name "FastQC" \
     --producer-version 1.0 \
     --criteria '{"required_modules":["Basic Statistics","Per base sequence quality"]}'

The value of ``required_modules`` can be a list of standard module names or a
comma-separated string. An empty list or empty string requires no modules.
Present recognized modules are still validated even when they are not in the
required list.

Add FastQC components to a layout
---------------------------------

Add component placements to a tab's ``components`` list. Set ``artifact`` to
the artifact's **type** from the manifest (not its artifact id):

.. code-block:: yaml

   schema_version: "0.4.0"
   title: Sequencing report
   tabs:
     - title: FastQC
       components:
         - id: bio.fastqc_overview
           parameters:
             artifact: your.pipeline.fastqc
         - id: bio.fastqc_per_base_sequence_quality
           parameters:
             artifact: your.pipeline.fastqc

The available component IDs are listed in the
:doc:`FastQC reference <../../reference/content/fastqc>`.

Show a chart's data table
-------------------------

The chart components accept the ``include_table: true`` parameter to include a
disclosure containing the module's complete data table:

.. code-block:: yaml

   - id: bio.fastqc_per_base_n_content
     parameters:
       artifact: your.pipeline.fastqc
       include_table: true

The table is always present in the report if declared. Tables can increase
report size, so include them where readers need the underlying values.

Compare multiple FastQC samples
-------------------------------

Declare each sample's FastQC report as a separate artifact. Give the artifacts
types that follow a common naming pattern, for example:

* ``your.pipeline.fastqc.sample-a``
* ``your.pipeline.fastqc.sample-b``

Each artifact must use the ``bio.fastqc`` format. Multi-report components read
these individual reports; they do not require a combined FastQC artifact.

In the manifest, declare a dimension catalog linking display values to
artifact-address tokens:

.. code-block:: yaml

   dimensions:
     sample:
       - value: Sample A
         token: sample-a
       - value: Sample B
         token: sample-b

This is a manifest fragment, not a complete manifest. Retain the manifest's
artifact declarations and other required fields.

Add multi-report placements to the layout:

.. code-block:: yaml

   - id: bio.fastqc_multi_overview
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample

   - id: bio.fastqc_multi_basic_statistics
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample

   - id: bio.fastqc_multi_per_base_sequence_quality
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample
       include_table: true

The ``{sample}`` placeholder expands to each recorded token. Display labels
come from the corresponding values. Each expanded address selects an artifact
by its type, not its id.

Select or reorder samples
~~~~~~~~~~~~~~~~~~~~~~~~~

By default, components use the manifest dimension's complete axis in recorded
order. Supply ``axis`` to select a subset or change the display order:

.. code-block:: yaml

   - id: bio.fastqc_multi_overview
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample
       axis:
         - value: Sample B
           token: sample-b
         - value: Sample A
           token: sample-a

Recorded value/token pairs must be retained exactly. If the manifest has no
catalog for the selected dimension, an explicit axis is required.

Control multi-report table viewports and copying
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

All multi-report components accept core table viewport and copy policies:

.. code-block:: yaml

   - id: bio.fastqc_multi_per_base_sequence_quality
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample
       include_table: true
       max_visible_rows: 12
       copy_rows: visible

Each table independently displays up to 12 body rows in its enhanced
viewport. All supplied rows remain in the report HTML.

With ``copy_rows: visible``, copying selects matching rows visible in the
current viewport. The default, ``copy_rows: all``, copies all matching rows.
Omit ``max_visible_rows`` for unrestricted table viewports.

Show complete multi-report chart data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Set ``include_table: true`` on a multi-report chart to include complete
reported data tables and any supplied module metadata:

.. code-block:: yaml

   - id: bio.fastqc_multi_sequence_duplication_levels
     parameters:
       artifact: "your.pipeline.fastqc.{sample}"
       dimension: sample
       include_table: true

The sample status table remains visible when ``include_table`` is false.
The multi-report overview, General Statistics, and Overrepresented Sequences
components always render their tables and do not accept ``include_table``.

Interpret multi-report comparisons
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Status colors represent FastQC's reported Pass, Warn, or Fail decisions.
General Statistics numeric bars and percentage heatmap colors represent
magnitude, not individual QC decisions.

Missing artifacts and modules are identified explicitly. Missing bins and
adapter columns remain gaps rather than becoming zero. Counts are not
normalized across samples, and per-base quality lines show reported means
rather than reconstructed quality distributions.

Use the underlying tables when exact supplied values or additional columns
are needed.
