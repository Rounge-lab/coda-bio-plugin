============
QUAST how-to
============

This page covers common tasks for using the QUAST components. For complete
format, parameter, and output details, see the
:doc:`QUAST reference <../../reference/content/quast>`.

Prepare and verify a QUAST report
---------------------------------

Use QUAST's tab-separated report, such as ``report.tsv``. The plugin reads
the TSV data directly; it does not read a QUAST HTML report or discover files
inside a result directory.

From the directory containing ``report.tsv``, run:

.. code-block:: console

   workflow-coda verify manifest.json report.tsv \
     --id quast-report \
     --type your.pipeline.quast.report \
     --format bio.quast_report \
     --schema-version 1.0 \
     --producer-name "QUAST" \
     --producer-version 5.2.0

Use the actual producer version for your run. The TSV itself does not establish
that version.

The command creates a manifest with a complete artifact declaration when
verification succeeds. The artifact type, ``your.pipeline.quast.report``
in this example, is the value used by component placements.

By default, verification requires no particular metric rows. To require
specific metrics, pass criteria as JSON:

.. code-block:: console

   workflow-coda verify manifest.json report.tsv \
     --id quast-report \
     --type your.pipeline.quast.report \
     --format bio.quast_report \
     --schema-version 1.0 \
     --producer-name "QUAST" \
     --producer-version 5.2.0 \
     --criteria '{"required_metrics":["# contigs","N50","GC (%)"]}'

``required_metrics`` accepts a list of labels or a comma-separated string.
An empty list or empty string requires no metrics.

Requirements check presence, not numeric availability: a present row
containing only dashes satisfies a requirement. Recognized metrics are still
validated even when they are not required.

Add report components to a layout
---------------------------------

Set ``artifact`` to the artifact's manifest type, not its id or filename:

.. code-block:: yaml

   schema_version: "0.5.0"
   title: Assembly evaluation
   tabs:
     - title: QUAST
       components:
         - id: bio.quast_assembly_statistics
           parameters:
             artifact: your.pipeline.quast.report

         - id: bio.quast_contiguity
           parameters:
             artifact: your.pipeline.quast.report

         - id: bio.quast_alignment
           parameters:
             artifact: your.pipeline.quast.report

         - id: bio.quast_misassemblies
           parameters:
             artifact: your.pipeline.quast.report

         - id: bio.quast_unaligned
           parameters:
             artifact: your.pipeline.quast.report

         - id: bio.quast_mismatches
           parameters:
             artifact: your.pipeline.quast.report

Tables are always visible. Do not add ``include_table`` or multi-report
parameters such as ``dimension`` and ``axis``.

A single QUAST report may already contain several assemblies. Components
preserve those assembly columns and display them as table rows.

Use detailed reports
--------------------

Register detailed reports as independent artifacts with the corresponding
formats:

.. list-table::
   :header-rows: 1

   * - Typical file
     - Artifact format
     - Components
   * - ``misassemblies_report.tsv``
     - ``bio.quast_misassemblies_report``
     - Misassemblies; mismatches and indels.
   * - ``unaligned_report.tsv``
     - ``bio.quast_unaligned_report``
     - Unaligned measurements.

For example, verify a detailed misassemblies report from its directory:

.. code-block:: console

   workflow-coda verify manifest.json misassemblies_report.tsv \
     --id quast-misassemblies \
     --type your.pipeline.quast.misassemblies \
     --format bio.quast_misassemblies_report \
     --schema-version 1.0 \
     --producer-name "QUAST" \
     --producer-version 5.2.0

Select the resulting artifact type in a placement:

.. code-block:: yaml

   - id: bio.quast_misassemblies
     parameters:
       artifact: your.pipeline.quast.misassemblies
       caption: Detailed misassembly breakdown for this evaluation scope.

   - id: bio.quast_mismatches
     parameters:
       artifact: your.pipeline.quast.misassemblies

A detailed report need not contain every supported metric. Components display
the supplied metrics they support and return an unavailable outcome when
none are present.

Use reference-free reports
--------------------------

Reference-free main reports also use ``bio.quast_report``:

.. code-block:: yaml

   - id: bio.quast_assembly_statistics
     parameters:
       artifact: your.pipeline.quast.reference_free

   - id: bio.quast_contiguity
     parameters:
       artifact: your.pipeline.quast.reference_free

Reference-dependent metrics may be absent. They are not filled with zero.
Only add placements relevant to the metrics supplied by that artifact.

Verify a reference-summary matrix
---------------------------------

Reference-summary TSVs contain reference rows and assembly columns. Their
format is ``bio.quast_summary``.

Supply the metric identity explicitly during verification. For example,
for a genome-fraction matrix:

.. code-block:: console

   workflow-coda verify manifest.json Genome_fraction.tsv \
     --id quast-genome-fraction \
     --type your.pipeline.quast.summary.genome_fraction \
     --format bio.quast_summary \
     --schema-version 1.0 \
     --producer-name "metaQUAST" \
     --producer-version 5.2.0 \
     --criteria '{"metric":"genome_fraction"}'

The filename is illustrative. Metric identity is not inferred from it.

Supported identities are:

* ``genome_fraction``
* ``nga50``
* ``misassemblies``
* ``mismatches_per_100_kbp``

Use the actual producer version for your run. Each summary matrix is verified
independently.

Add a reference heatmap
-----------------------

Use the same metric identity in the component parameters:

.. code-block:: yaml

   - id: bio.quast_reference_heatmap
     parameters:
       artifact: your.pipeline.quast.summary.genome_fraction
       metric: genome_fraction
       caption: Genome fraction for the supplied reference-by-assembly matrix.

The component requires ``metric`` even when the manifest includes a
verification record. This keeps rendering independent of verification
metadata.

The heatmap is an enhanced HTML table with shaded cells. Exact supplied values
remain visible, searchable, sortable, and copyable.

Genome fraction uses a fixed 0–100 shading scale. Other metrics use the largest
available value across the entire matrix. Shading shows magnitude, not a
quality judgment.

An all-unavailable NGA50 matrix is valid data. It renders with dashes, no
shading, and an explicit notice rather than becoming an error.

Keep evaluation scopes separate
-------------------------------

Combined-reference, per-reference, and reference-free reports can differ in
assembly membership and reported values.

Declare each independently supplied report with a distinct artifact type.
Select those types explicitly:

.. code-block:: yaml

   - id: bio.quast_misassemblies
     parameters:
       artifact: your.pipeline.quast.combined
       caption: Combined-reference evaluation.

   - id: bio.quast_misassemblies
     parameters:
       artifact: your.pipeline.quast.reference_alpha
       caption: Evaluation against reference alpha.

Components do not search result directories or merge reports. Captions are a
useful way to make the evaluation scope visible to readers.

Interpret tables and missing values
-----------------------------------

A dash means the producer reported an unavailable value. It is not zero.
An absent metric row is a separate case and is not synthesized.

Numeric bars show magnitude:

* Percentages use a fixed 0–100 scale.
* Other numeric columns use their largest available value.
* Compound unaligned counts retain their literal representation without bars.

For example, ``933 + 18 part`` reports fully unaligned contigs followed by
partially unaligned contigs. It is not collapsed into one count.

Numeric columns containing dashes use text sorting. Use the underlying values
when exact comparisons are needed.

Mismatch and indel counts, lengths, and rates retain their units. Contiguity
summary metrics retain their distinct denominators and scopes; they do not
provide complete contiguity curves.

Build the report
----------------

After preparing a manifest containing the artifacts selected by the layout,
build the report:

.. code-block:: console

   workflow-coda build manifest.json layout.yaml -o report.html

Run the bundled preview
-----------------------

From the repository root:

.. code-block:: console

   pixi run -e docs docs-quast-verify
   pixi run -e docs docs-preview-quast

The preview task already depends on verification, so running
``docs-preview-quast`` alone is sufficient.

The preparation script generates synthetic TSV fixtures and a verified
manifest. The preview is written to
``docs/source/_static/previews/quast.html``.

These demonstration values are not measurements from a biological QUAST run.
