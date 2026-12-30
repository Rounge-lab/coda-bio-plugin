=================
Annotation how-to
=================

This page covers common tasks for presenting GenBank annotations in
workflow-coda reports. For complete parameter and output details, see the
:doc:`Annotation reference <../../reference/content/annotation>`.

Prepare and verify a GenBank artifact
-------------------------------------

From the directory containing your GenBank file, run:

.. code-block:: console

   workflow-coda verify manifest.json annotations.gb \
     --id annotation \
     --type your.pipeline.annotations \
     --format bio.genbank \
     --schema-version 1.0 \
     --producer-name "Annotation pipeline" \
     --producer-version 1.0

Replace the producer information with the tool or workflow that produced your
annotations.

The artifact format is ``bio.genbank``. The artifact type,
``your.pipeline.annotations`` in this example, is the address used by component
placements.

An artifact can contain multiple GenBank records. Annotation plots do not
require defined nucleotide sequence content when record length and feature
locations are usable.

Verification does not establish biological correctness, validate gene models,
or confirm reported translations.

Add an overview, plot, and complete table
-----------------------------------------

Set ``artifact`` to the manifest's artifact **type**, not its artifact id:

.. code-block:: yaml

   schema_version: "0.5.0"
   title: Genome annotations
   tabs:
     - title: Annotation
       components:
         - id: bio.annotation_overview
           parameters:
             artifact: your.pipeline.annotations

         - id: bio.genome_annotation
           parameters:
             artifact: your.pipeline.annotations
             layout: linear

         - id: bio.annotation_table
           parameters:
             artifact: your.pipeline.annotations
             max_visible_rows: 12
             copy_rows: all

This plot placement assumes the artifact contains one record. For multiple
records, select a record explicitly.

Select a record
---------------

Use the overview's record inventory to identify the exact record identifier,
then set ``record_id``:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       layout: linear

   - id: bio.annotation_table
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       max_visible_rows: 12

A genome plot requires explicit selection for a multi-record artifact.
The annotation table includes all records unless ``record_id`` is supplied.

Combine annotation artifacts
----------------------------

Declare each GenBank file as a separate artifact with a common type pattern,
for example:

* ``your.pipeline.annotations.sample-a``
* ``your.pipeline.annotations.sample-b``

Each artifact must use the ``bio.genbank`` format.

Declare a dimension catalog in the manifest:

.. code-block:: yaml

   dimensions:
     sample:
       - value: Sample A
         token: sample-a
       - value: Sample B
         token: sample-b

This is a manifest fragment, not a complete manifest. Retain the artifact
declarations and other required fields.

Use the existing overview and table component IDs with ``dimension``:

.. code-block:: yaml

   - id: bio.annotation_overview
     parameters:
       artifact: "your.pipeline.annotations.{sample}"
       dimension: sample
       max_visible_rows: 12

   - id: bio.annotation_table
     parameters:
       artifact: "your.pipeline.annotations.{sample}"
       dimension: sample
       max_visible_rows: 12
       copy_rows: all

The placeholder expands to each binding's token. A leading dimension column
identifies each row's artifact binding.

Records with matching identifiers remain separate. Overview totals sum
available records without deduplication, so shared records may be counted
more than once.

Select or reorder artifacts
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Supply ``axis`` to select a subset or change its order:

.. code-block:: yaml

   - id: bio.annotation_table
     parameters:
       artifact: "your.pipeline.annotations.{sample}"
       dimension: sample
       axis:
         - value: Sample B
           token: sample-b
         - value: Sample A
           token: sample-a
       max_visible_rows: 12

Recorded value/token pairs must be retained exactly. If the manifest has no
catalog for the selected dimension, an explicit axis is required.

Select the same record across artifacts
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ``record_id`` to retain every exact match across available artifacts:

.. code-block:: yaml

   - id: bio.annotation_table
     parameters:
       artifact: "your.pipeline.annotations.{sample}"
       dimension: sample
       record_id: chromosome.1
       max_visible_rows: 12

Artifacts without that identifier are identified as having no matching record.
They are not treated as unavailable. If no available artifact contains the
identifier, selection raises an error.

Unavailable artifacts are explained separately. Available artifacts still
render unless all selected artifacts are unavailable. Malformed or
wrong-format artifacts remain errors.

Plot artifacts separately
~~~~~~~~~~~~~~~~~~~~~~~~~

``bio.genome_annotation`` does not accept ``dimension`` or ``axis``.
Use separate placements with concrete artifact types and exact record
identifiers when comparing plots:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations.sample-a
       record_id: chromosome.1

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations.sample-b
       record_id: chromosome.1

Select feature types
--------------------

The plot defaults to ``CDS``, ``tRNA``, and ``rRNA``. Supply ``feature_types``
to change the selection:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       feature_types: [CDS, tRNA, rRNA, misc_feature]

Feature-type selection affects only the plot. The complete annotation table
retains source features independently of this selection.

Color by a reported qualifier
-----------------------------

Use ``group_by`` to select a category:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       group_by: qualifier:function

This uses supplied ``function`` qualifier values. It does not infer function
from product names.

Features without the qualifier use the muted ``Not supplied`` category.
Multiple supplied values appear together in the legend.

Alternatively, use ``group_by: type`` or ``group_by: strand``. Arrow direction
continues to indicate strand regardless of color grouping.

Configure genomic ticks
------------------------

Set ``tick_step`` to a positive integer interval in base pairs:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       tick_step: 10000

Omit the parameter for automatic ticks. Choose an interval appropriate to the
record length; configurations producing more than 1,000 candidate ticks are
rejected.

Ticks remain fixed when zooming. Circular plots suppress nearby labels to
avoid crowding around the origin.

Use the linear range slider
---------------------------

Linear plots include a horizontal range slider beneath the annotation lanes.
Use it to select an interval, or pan and zoom horizontally in the main plot.

Hover over an arrow's filled interior or its label to inspect feature details.
Pan mode does not require disabling hover; release the mouse button before
inspecting a feature.

Origin-spanning features remain separate parts at opposite ends of the axis.

Use circular layout
-------------------

Set ``layout: circular``:

.. code-block:: yaml

   - id: bio.genome_annotation
     parameters:
       artifact: your.pipeline.annotations
       record_id: chromosome.1
       layout: circular
       group_by: type
       tick_step: 10000

The origin appears at twelve o'clock and genomic coordinates increase
clockwise. Forward arrows point clockwise; reverse arrows point
counterclockwise.

Features occupy concentric tracks, with compound parts retained separately.
Circular plots support pan and zoom but do not include the linear range slider.

Circular presentation does not establish circular topology. A record that
does not report circular topology receives an explanatory notice.

Inspect coordinates and reported translations
---------------------------------------------

Hover shows the full location, nominal span coordinates where applicable,
summed feature length, and supplied identifiers and products. Compound features
also identify the part being inspected.

For compound features, the bounding span is not the feature length.
In particular, an origin-spanning feature can have parts near both ends of the
coordinate axis while covering only a small fraction of the record.

Reported translations appear in hover when the source feature supplies a
``translation`` qualifier. Long values are truncated to a 160-character preview
with an explicit notice. The reported length is shown separately.

To inspect the complete value, open the feature's qualifier disclosure in
``bio.annotation_table``. No separate translation component is needed.

The plugin does not compute missing translations or validate reported protein
sequences.

Control table viewports and copying
-----------------------------------

Use core table policies on the overview or annotation table:

.. code-block:: yaml

   - id: bio.annotation_table
     parameters:
       artifact: your.pipeline.annotations
       max_visible_rows: 12
       copy_rows: visible

All rows remain in the report HTML. ``copy_rows: visible`` copies matching rows
visible in the current viewport; the default ``copy_rows: all`` copies all
matching rows.

Omit ``max_visible_rows`` for unrestricted table viewports.

Interpret omission notices
--------------------------

Remote locations, unknown endpoints, and between-base sites are not rendered
as local interval polygons. The plot explains these omissions, and the source
features remain available in the complete annotation table.

Fuzzy endpoints use nominal coordinates and are identified in hover.

In-arrow labels are shown only when the initial-view fit estimate permits.
Missing labels do not mean missing annotations. Use hover and the complete
table for authoritative reported values.
