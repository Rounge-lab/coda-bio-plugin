==================
Taxonomy reference
==================

The taxonomy components display supplied abundance profiles. They do not run
a taxonomic classifier, infer missing assignments, or normalize profiles.

Artifact formats
----------------

Each UTF-8 TSV artifact represents one profile.

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Format
     - Content
   * - ``bio.taxonomy_abundance``
     - Compact abundance records with ordered taxonomic rank columns and
       optional feature identifiers.
   * - ``bio.taxonomy_nodes``
     - Explicit hierarchy nodes with parent relationships and separate
       direct or cumulative clade observations.

Both formats declare their scope in metadata before the TSV header.

Required metadata
-----------------

.. code-block:: text

   # schema_version=1.0
   # ranks=domain,genus
   # units=percent
   # denominator=supplied_features
   # completeness=complete

.. list-table::
   :header-rows: 1

   * - Key
     - Meaning
   * - ``schema_version``
     - Taxonomy artifact schema version. The supported version is ``1.0``.
   * - ``ranks``
     - Ordered, comma-separated rank keys, from broader to narrower ranks.
       Keys must be unique lowercase snake_case names.
   * - ``units``
     - ``count``, ``fraction``, or ``percent``.
   * - ``denominator``
     - Explicit identity of the population or measurement scope used by
       the supplied abundances.
   * - ``completeness``
     - ``complete`` or ``subset``, describing the supplied profile's scope.

Metadata uses ``# key=value`` lines. Missing required keys, duplicate keys,
unknown keys, empty values, and unsupported schema versions are rejected.

Choose a denominator that accurately describes the source measurements.
Using the same string for unrelated measurement scopes does not make those
profiles biologically comparable.

``completeness=complete`` is a scope declaration, not a guarantee that every
numeric observation is available. Explicitly missing observations remain
missing under either completeness declaration.

Compact abundance format
------------------------

The TSV header contains:

* One column for every declared rank.
* ``abundance``.
* Optionally, ``feature_id``.

For example, the following uses literal tabs between fields:

.. code-block:: text

   feature_id	domain	genus	abundance
   f1	Bacteria	Alpha	40
   f2	Bacteria	Beta	20
   f3	Bacteria		10

Header columns may appear in a different order. Duplicate column names,
unknown columns, and rows whose widths do not match the header are rejected.

Feature identifiers, when supplied, must contain visible text and be unique
within the artifact.

Without ``feature_id``, each row remains a separate source record. Repeated
taxonomic lineages are permitted: their records contribute independently,
while their shared hierarchy nodes are represented once.

Empty rank fields mean that assignment was not supplied at that rank.
A deeper assignment does not invent a missing ancestor. Skipped ranks are
permitted.

Every compact abundance row supplies a direct observation:

* A finite, non-negative number is an available measurement.
* An empty abundance field is an explicitly unavailable measurement.
* A reported zero remains zero.

The parser preserves the original abundance text and source location.
Structural hierarchy nodes do not add abundance to the supplied records.

Explicit node format
--------------------

Required columns are:

* ``node_id``
* ``parent_id``
* ``node_kind``
* ``rank``
* ``name``
* ``abundance``
* ``value_kind``

Optional columns are:

* ``taxon_id``
* ``taxonomy_namespace``
* ``reported_count``

For example:

.. code-block:: text

   node_id	parent_id	node_kind	rank	name	abundance	value_kind
   r		root		Profile root	100	clade
   a	r	taxon	genus	Alpha	40	direct
   b	r	taxon	genus	Beta	40	direct

Supported node kinds are ``root``, ``taxon``, ``unknown``, ``feature``, and
``record``.

A profile requires exactly one root. Every other node requires an existing
parent. Children may appear before their parents in the source file.

Repeated rows for a node must supply the same node definition. A node can
have one direct observation and one clade observation, but duplicate
observations of the same kind are rejected.

.. list-table::
   :header-rows: 1

   * - Row fields
     - Meaning
   * - Empty ``abundance`` and empty ``value_kind``
     - Structural node definition without an abundance observation.
   * - Empty ``abundance`` with ``direct`` or ``clade``
     - Explicitly unavailable observation of that kind.
   * - Numeric ``abundance`` with ``direct``
     - Mass assigned directly to the node.
   * - Numeric ``abundance`` with ``clade``
     - Cumulative mass for the node and its descendants.

A numeric abundance requires ``value_kind``. Supported value kinds are
``direct`` and ``clade``.

``reported_count``, when supplied, must be a non-negative integer. It is
retained as source information, not substituted for abundance.

An external ``taxon_id`` may be supplied without a namespace.
``taxonomy_namespace`` requires a ``taxon_id``. External identity is not
inferred from labels or file paths.

Hierarchy validation
--------------------

The shared community model checks structural contracts:

* Node identifiers are unique.
* Parent relationships are valid and acyclic.
* Feature and source-record nodes cannot have children.
* Declared ranks progress from broader to narrower along each branch,
  including through intervening unranked nodes.
* Root and terminal nodes do not carry incompatible taxonomic fields.
* Observation values are finite and non-negative.
* Fractions do not exceed one; percentages do not exceed 100, subject to
  the applicable numeric allowance.

Counts have no universal upper bound.

Structural validation does not normalize observations or fill unavailable
values. Hierarchy reconciliation additionally checks cumulative mass and
direct/clade consistency.

Direct and clade reconciliation
-------------------------------

Direct and clade observations are separate constraints. They must not be
summed as independent contributions.

When a node's clade total and all child totals are established, an absent
direct observation may be inferred as the residual:

.. code-block:: text

   residual direct mass = reported clade total - sum of child totals

In the explicit example above, the root has 20 units of residual direct
mass, and the two children have 40 units each. The profile total is 100,
not 180.

Residual mass is not assigned to invented child taxa.

An explicitly unavailable direct observation is not replaced by a residual
or a structural zero. Incomplete child totals also prevent residual inference.

An explicitly unavailable clade observation remains unavailable even when
some underlying mass is known. Established mass can be retained separately
as a lower bound.

Incompatible constraints are rejected rather than silently repaired.
Numeric allowances handle arithmetic noise and any applicable source
rounding tolerance without rewriting reported source values.

Verifier criteria
-----------------

Both taxonomy formats support:

.. list-table::
   :header-rows: 1

   * - Criterion
     - Type
     - Default
     - Meaning
   * - ``min_rows``
     - Non-negative integer or digit string
     - ``0``
     - Minimum number of abundance observation rows.
   * - ``required_ranks``
     - List of strings or comma-separated string
     - Empty list
     - Rank keys required to be declared in metadata.

Structural node rows do not count toward ``min_rows``. Explicitly unavailable
observations are still observations.

``required_ranks`` checks declaration, not complete assignment. A declared
genus rank can satisfy the requirement even when some records lack a genus.

Booleans, invalid numeric criteria, duplicate rank requirements, undeclared
required ranks, and unknown criteria are rejected.

Verification records retain scope metadata and include observation and node
counts, available ranks, missing-observation counts, unresolved direct-node
counts, and the root total when established.

Successful verification does not imply that a complete sunburst can be drawn.
Valid profiles may contain explicitly unavailable measurements.

Components
----------

.. list-table::
   :header-rows: 1

   * - Component ID
     - Selection
     - Output
   * - ``bio.taxonomy_table``
     - One artifact or a dimension-selected cohort
     - Hierarchy abundance table and complete reported-observation disclosure.
   * - ``bio.taxonomy_sunburst``
     - One artifact
     - Hierarchy figure using non-overlapping direct mass.
   * - ``bio.taxonomy_multi_abundance``
     - Dimension-selected cohort
     - Horizontal stacked rank-abundance comparison with a native rank selector.

Single-artifact selection uses the manifest artifact's **type**, not its id
or filename. Both taxonomy formats are supported.

Common parameters
-----------------

Components accept ``artifact`` and optional ``caption``.

Captions must contain visible text and are escaped rather than interpreted
as HTML. Unknown parameters are rejected.

Table parameters
----------------

``bio.taxonomy_table`` accepts:

.. list-table::
   :header-rows: 1

   * - Parameter
     - Default
     - Meaning
   * - ``max_visible_rows``
     - Unrestricted
     - Strictly positive integer limiting each enhanced table viewport.
       Booleans are rejected.
   * - ``copy_rows``
     - ``all``
     - Copy all matching rows, or use ``visible`` to copy matching rows
       visible in the viewport.
   * - ``round_digits``
     - Disabled
     - Non-negative integer controlling numeric table text.
       Omit or use null to disable rounding. Booleans are rejected.

Policies apply independently to the hierarchy and source-detail tables.
Viewport restrictions do not remove rows from the HTML.

Tables use workflow-coda's core sorting, filtering, copying, scrolling, and
printing enhancements.

Source abundance literals, feature identifiers, and other source details
remain distinct from derived numeric fields. Rounding is presentation-only
and does not change source observations or magnitude calculations.

Reported direct and clade observations remain separate source rows.
Do not sum the complete-source detail table to obtain profile abundance.

Numeric bars show magnitude, not taxonomic confidence or biological quality.
Unavailable values have no magnitude decoration.

Sunburst parameters and interpretation
--------------------------------------

``bio.taxonomy_sunburst`` accepts optional ``color_rank``, which must name a
declared rank.

Colors identify branches at the selected rank and are inherited by their
descendants. Branches without an assignment at that rank, including explicit
unknown taxonomy, remain muted.

The figure uses direct mass rather than cumulative clade values as independent
sector contributions. Structural nodes do not add mass. Hover distinguishes
reported direct abundance, structural zeros, and inferred residual abundance.

The figure does not fabricate missing observations. A profile whose required
hierarchy abundance cannot be established returns an unavailable outcome
directing readers to ``bio.taxonomy_table``.

Empty profiles and established profiles with no positive direct mass render
an explanatory notice without a Plotly figure.

Dimension selection
-------------------

For table cohorts and multi-abundance comparisons, set:

.. code-block:: yaml

   artifact: "your.pipeline.taxonomy.{sample.token}"
   dimension: sample

Supported placeholders for dimension ``sample`` are:

* ``{sample}`` and ``{sample.token}``: substitute the recorded token.
* ``{sample.value}``: substitute the recorded display value.

Expanded addresses must be valid, unique artifact types.

If ``axis`` is omitted, the manifest must declare the dimension.
An explicit non-empty axis can select and reorder recorded bindings while
retaining their value/token pairs. Without a manifest dimension catalog,
an explicit axis supplies the bindings.

Supplying ``axis`` without ``dimension`` is invalid. The sunburst component
does not accept dimension-based selection.

Multi-abundance parameters
--------------------------

``bio.taxonomy_multi_abundance`` requires dimension-based selection and
accepts:

.. list-table::
   :header-rows: 1

   * - Parameter
     - Meaning
   * - ``rank``
     - Optional initial rank for the figure. Must name a declared rank.
   * - ``top_n``
     - Strictly positive integer limiting retained leading categories
       at each rank. Booleans are rejected.

The figure includes a native dropdown for switching ranks.
``rank`` chooses its initial state.

The component does not add a source table and rejects ``include_table`` and
table presentation parameters. Use ``bio.taxonomy_table`` with the same
dimension selection for complete source records.

Multi-abundance interpretation
------------------------------

Profiles must have compatible scope metadata and ordered rank declarations.
The component does not convert units, reconcile denominators, or normalize
totals to make incompatible profiles comparable.

Rank aggregation counts non-overlapping direct mass once:

* Assigned mass is grouped at the requested rank.
* Missing intermediate assignments remain unresolved beneath the nearest
  supplied broader assignment.
* Mass without an applicable assignment remains unknown.
* Categories beyond the retained leading categories contribute to ``Other``.

Labels alone do not establish identity. Identically named taxa under
different supplied lineages remain separate.

Absent categories and explicitly unavailable category values are not
silently converted to zero. Known lower bounds are retained separately
rather than substituted for unavailable totals.

Established values remain visible in partial stacks. An incomplete-composition
marker warns that a partial stack is not a complete profile total.
An incomplete ``Other`` category is not plotted as its known lower bound.

Values are displayed in their supplied units without normalization.
A complete subset profile is still a subset, not a reconstructed whole
community.

Colors restart independently at each rank. Unknown, unresolved, and
``Other`` categories use muted styling rather than consuming assigned-taxon
series colors.

Reported zeros remain in source observations and tables, but zero direct
mass does not create a display category in rank aggregation.

Output behavior
---------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Selected artifact unavailable
     - Returns an unavailable outcome or, for a cohort with usable artifacts,
       identifies the omitted selection.
   * - Fewer than two available comparison profiles
     - Multi-abundance comparison returns an unavailable outcome.
   * - Empty profile
     - Valid empty result; table and sunburst components render an
       explanatory notice.
   * - Explicitly unavailable abundance
     - Remains missing, not zero.
   * - Reported zero
     - Preserved as an available observation.
   * - Wrong artifact format
     - Configuration error, not an unavailable sample.
   * - Malformed or inconsistent artifact
     - Reading or validation raises an error.
   * - Incompatible comparison scope
     - Rejected rather than converted or normalized.

Figures include presentation-only light/dark theme updates. Theme changes
do not replace measurements or reset rank-selection state.

Scope and limitations
---------------------

The plugin displays supplied taxonomy and abundance. It does not:

* Classify features or resolve taxonomic synonyms.
* Recover missing ancestors from deeper labels.
* Assign residual mass to invented taxa.
* Infer taxonomy database identity from paths.
* Convert count profiles into relative abundance.
* Deduplicate source records across selected artifacts.
* Assign taxonomic confidence or QC decisions from abundance magnitude.

Use captions and accurate scope metadata to explain how each profile was
produced and what its measurements represent.

Preview
-------

The example includes all taxonomy components.

All preview values are explicitly synthetic demonstration data, not outputs
from a biological run.

.. raw:: html

   <iframe
     src="../../_static/previews/taxonomy.html"
     title="Taxonomy component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/taxonomy.html>`_.

:download:`Download source layout.yaml <../../../examples/taxonomy/layout.yaml>`
