===============
Taxonomy how-to
===============

For complete format and interpretation details, see the
:doc:`Taxonomy reference <../../reference/content/taxonomy>`.

Prepare a compact abundance profile
-----------------------------------

Use ``bio.taxonomy_abundance`` when your source data consists of abundance
records with taxonomic rank assignments.

Create a UTF-8 TSV file with metadata followed by a header and records.
The following example uses literal tabs:

.. code-block:: text

   # schema_version=1.0
   # ranks=domain,genus
   # units=percent
   # denominator=supplied_features
   # completeness=subset
   feature_id	domain	genus	abundance
   f1	Bacteria	Alpha	40
   f2	Bacteria	Beta	20
   f3	Bacteria		10

This explicitly describes a subset profile. Its supplied records total 70;
the plugin does not rescale them to 100.

Use metadata that matches your actual measurement scope. Declare ranks from
broader to narrower, and use the same ordered vocabulary for profiles you
intend to compare.

Leave a rank field empty when that assignment was not supplied. Do not fill
it with an inferred ancestor merely because a deeper assignment is available.

Leave abundance empty only when the measurement is explicitly unavailable.
Write ``0`` when the measurement is available and zero.

If feature identifiers are unavailable, omit the ``feature_id`` column.
Each remaining row still contributes as a separate source record.

Verify the artifact
-------------------

From the directory containing ``taxonomy.tsv``, run:

.. code-block:: console

   workflow-coda verify manifest.json taxonomy.tsv \
     --id taxonomy \
     --type your.pipeline.taxonomy \
     --format bio.taxonomy_abundance \
     --schema-version 1.0 \
     --producer-name "your-taxonomy-exporter" \
     --producer-version 1.0

Replace the producer name and version with those of the process that created
your artifact.

Require observations and declared ranks by adding criteria:

.. code-block:: console

   --criteria '{"min_rows":1,"required_ranks":["domain","genus"]}'

Required ranks must be declared, but need not be assigned on every record.

Verification checks supported structure and abundance consistency. It does
not establish biological quality or guarantee that all observations are
available.

Display hierarchy and source details
------------------------------------

Add a table placement to a tab's ``components`` list:

.. code-block:: yaml

   - id: bio.taxonomy_table
     parameters:
       artifact: your.pipeline.taxonomy
       caption: Supplied taxonomy abundance for the exported feature subset.

Set ``artifact`` to the manifest artifact's **type**, not its id or filename.

The table includes hierarchy abundance and a collapsed disclosure containing
complete reported observations and source details.

Use the disclosure to inspect original abundance text, source records, and
explicit missingness. Reported zeros are retained.

Control table presentation
--------------------------

.. code-block:: yaml

   - id: bio.taxonomy_table
     parameters:
       artifact: your.pipeline.taxonomy
       max_visible_rows: 20
       copy_rows: visible
       round_digits: 2

Both tables retain all source rows in the HTML.

``max_visible_rows`` limits each enhanced viewport.
``copy_rows: visible`` copies matching rows visible in that viewport.
The default, ``copy_rows: all``, copies all matching rows.

Rounding formats numeric table text without changing source observations,
preserved source literals, or magnitude calculations.

Display a sunburst
------------------

.. code-block:: yaml

   - id: bio.taxonomy_sunburst
     parameters:
       artifact: your.pipeline.taxonomy
       color_rank: genus
       caption: Direct abundance grouped by supplied genus branches.

The selected rank must be declared. Its branch colors are inherited by
descendants. Branches without an assignment at that rank remain muted.

The figure displays non-overlapping direct mass, not a sum of cumulative
clade observations.

If hierarchy abundance cannot be fully established, the component returns
an unavailable outcome. Use the taxonomy table to inspect partial data.
Empty or zero-mass profiles render a notice rather than an empty figure.

Supply an explicit hierarchy
----------------------------

Use ``bio.taxonomy_nodes`` when the source provides parent relationships
or cumulative clade totals.

For example:

.. code-block:: text

   # schema_version=1.0
   # ranks=domain,genus
   # units=percent
   # denominator=supplied_features
   # completeness=complete
   node_id	parent_id	node_kind	rank	name	abundance	value_kind
   r		root		Profile root	100	clade
   a	r	taxon	genus	Alpha	40	direct
   b	r	taxon	genus	Beta	40	direct

Verify it with the corresponding format:

.. code-block:: console

   workflow-coda verify manifest.json taxonomy_nodes.tsv \
     --id taxonomy-nodes \
     --type your.pipeline.taxonomy.nodes \
     --format bio.taxonomy_nodes \
     --schema-version 1.0 \
     --producer-name "your-taxonomy-exporter" \
     --producer-version 1.0

Both the table and sunburst components accept the resulting artifact.

In this example, the root's clade total is 100 and its children account for
80. The remaining 20 is residual direct mass at the root, not an invented
taxon.

Do not add the root's cumulative 100 to the children's 80.

Distinguish absent and unavailable observations
-----------------------------------------------

In an explicit node artifact:

* Empty ``abundance`` and empty ``value_kind`` define a structural node.
* Empty ``abundance`` with ``value_kind: direct`` records explicitly
  unavailable direct mass.
* Empty ``abundance`` with ``value_kind: clade`` records an explicitly
  unavailable cumulative total.
* Numeric zero with a value kind records an available zero.

These cases are not interchangeable. An explicitly unavailable direct
observation is not replaced by an inferred residual.

Compare multiple profiles
-------------------------

Verify each profile separately using a common artifact-type pattern:

* ``your.pipeline.taxonomy.sample-a``
* ``your.pipeline.taxonomy.sample-b``

Each artifact may use either supported taxonomy format, but the profiles
must have compatible scope metadata and ordered rank declarations.

Add a dimension catalog to the manifest:

.. code-block:: yaml

   dimensions:
     sample:
       - value: Sample A
         token: sample-a
       - value: Sample B
         token: sample-b

This is a manifest fragment. Retain verified artifact declarations and all
other required manifest fields.

Add the comparison:

.. code-block:: yaml

   - id: bio.taxonomy_multi_abundance
     parameters:
       artifact: "your.pipeline.taxonomy.{sample.token}"
       dimension: sample
       rank: genus
       top_n: 10
       caption: Supplied genus abundance; values are not normalized.

The placeholder expands to each recorded token. Display labels come from
the corresponding values.

``rank`` selects the initial rank. Readers can switch ranks using the
figure's dropdown. ``top_n`` limits retained leading categories at each rank;
remaining categories contribute to ``Other``.

At least two available profiles are required.

Show complete cohort source data
--------------------------------

Use a separate table placement with the same selection:

.. code-block:: yaml

   - id: bio.taxonomy_table
     parameters:
       artifact: "your.pipeline.taxonomy.{sample.token}"
       dimension: sample
       max_visible_rows: 20
       copy_rows: all

The combined tables retain sample identity. Their data columns follow the
same contracts as single-profile tables.

Do not add ``include_table`` to the multi-abundance component. It has no
source-table disclosure.

Select or reorder profiles
--------------------------

Supply an explicit axis:

.. code-block:: yaml

   - id: bio.taxonomy_multi_abundance
     parameters:
       artifact: "your.pipeline.taxonomy.{sample.token}"
       dimension: sample
       axis:
         - value: Sample B
           token: sample-b
         - value: Sample A
           token: sample-a
       rank: genus

Retain recorded value/token pairs exactly. Without a manifest catalog for
the selected dimension, provide an explicit non-empty axis.

Interpret partial stacks
------------------------

Known category values remain visible even when other category values are
unavailable. The incomplete-composition marker warns that the visible stack
is not a complete profile total.

An absent category is not automatically a reported zero. An unavailable
category is not plotted using its known lower bound. The same rule applies
to an incomplete ``Other`` category.

Missing intermediate assignments remain unresolved. Mass without an
applicable assignment remains unknown. Neither case is assigned to invented
taxa.

Colors distinguish assigned categories; muted categories identify unknown,
unresolved, and ``Other`` mass. Colors restart at each rank and do not indicate
taxonomic confidence.

Keep comparison scopes accurate
-------------------------------

Use matching metadata only when the underlying measurements actually share
that scope.

The plugin does not convert counts to percentages, reconcile different
denominators, or normalize subset totals. Changing metadata strings is not
a substitute for preparing comparable measurements.

Repeated source records contribute separately. Identical labels under
different supplied lineages do not automatically identify the same taxon.

Use captions to explain the source classifier, database, denominator, and
any filtering performed before export.

Build the report
----------------

After preparing the manifest and layout:

.. code-block:: console

   workflow-coda build manifest.json layout.yaml -o report.html

Malformed artifacts and incompatible comparisons raise errors rather than
silently becoming missing samples.
