====================
Annotation reference
====================

Artifact format
---------------

Annotation components select a GenBank artifact whose manifest format is
``bio.genbank``. One artifact can contain multiple records.

Each record supplies its declared length, reported metadata, source features,
locations, and qualifiers. Defined nucleotide sequence content is not required
for annotation plotting when the record has a usable length and drawable
feature locations.

Verification and rendering do not establish biological correctness. In
particular, they do not validate gene models, infer functional categories,
or compute protein translations.

Components
----------

.. list-table::
   :header-rows: 1

   * - Component ID
     - Output
   * - ``bio.annotation_overview``
     - Headline record and feature counts, with a record inventory table.
   * - ``bio.annotation_table``
     - Complete source-feature table with qualifier disclosures.
   * - ``bio.genome_annotation``
     - Linear or circular annotation plot for one selected record.

Common parameters
-----------------

Every component requires ``artifact``: the artifact **type** declared in the
manifest, not its artifact id. The selected artifact's format must be
``bio.genbank``.

Every component also accepts optional ``caption`` text.

Table parameters
----------------

The overview and annotation table accept core table policies:

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``max_visible_rows``
     - Strictly positive integer
     - Unrestricted
     - Maximum visible body rows in an enhanced table viewport.
       Booleans are rejected.
   * - ``copy_rows``
     - ``all`` or ``visible``
     - ``all``
     - Copy all matching rows, or only matching rows visible in the viewport.

The annotation table also accepts optional ``record_id``. For a single artifact,
it selects one record by its exact identifier. Without it, the table includes
features from all records. Selection across multiple artifacts is described
below.

Viewport restrictions do not remove rows from the report HTML. Sorting,
filtering, copying, scrolling, and printing use workflow-coda's core table
enhancements.

Multiple-artifact tables
------------------------

``bio.annotation_overview`` and ``bio.annotation_table`` also support
dimension-selected artifacts through their existing component IDs. Their
tables concatenate source rows rather than introducing a separate comparison
visualization.

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``dimension``
     - String
     - None
     - Lowercase manifest dimension name, such as ``sample``. Supplying it
       enables multiple-artifact selection.
   * - ``axis``
     - Non-empty list of value/token mappings
     - Manifest dimension axis
     - Explicit selected bindings, in display order. Requires ``dimension``.

With ``dimension`` supplied, ``artifact`` must be a template containing a
placeholder for that dimension. For dimension ``sample``:

* ``{sample}`` and ``{sample.token}`` substitute the binding's token.
* ``{sample.value}`` substitutes the binding's display value.

Expanded addresses must be valid artifact types and must be unique.
Unsupported placeholders and unresolved braces are rejected.

If ``axis`` is omitted, the manifest must declare the selected dimension.
An explicit axis can select and reorder recorded bindings, but must retain
their recorded value/token pairs. Without a manifest dimension catalog, an
explicit axis supplies the bindings.

Combined tables include a leading ``Dimension: <name>`` column containing
binding display values. This applies to record inventory, metadata,
feature-count, parser-diagnostic, feature-summary, and complete-qualifier
tables.

Rows follow axis order, then source order within each artifact. Record IDs and
source indexes are not rewritten. Matching record IDs in different artifacts
remain separate records.

Overview headline totals sum records across available artifacts without
deduplication. Shared records can be counted more than once; pooled sequence
length is not a unique genome size.

Record selection across artifacts
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

For ``bio.annotation_table``, ``record_id`` selects every exact match across
available artifacts. Without it, all records from available artifacts are
included.

An available artifact without that identifier is identified as having no
matching record, not as unavailable. If no available artifact contains the
identifier, record selection raises an error.

Availability
~~~~~~~~~~~~

Available artifacts still render when some selected artifacts are unavailable.
The component reports the number included and explains unavailable bindings.

Available artifacts with no features remain included. No placeholder feature
rows are fabricated.

If all selected artifacts are unavailable, the component returns an unavailable
outcome. Wrong-format and malformed artifacts remain errors; they are not
silently omitted.

Table viewport and copy policies apply independently to every combined table.
``include_table`` and ``round_digits`` are not accepted.

Genome plots remain single-artifact and reject ``dimension`` and ``axis``.

Plot parameters
---------------

.. list-table::
   :header-rows: 1

   * - Parameter
     - Type
     - Default
     - Meaning
   * - ``record_id``
     - String
     - Automatic for a single-record artifact
     - Exact record identifier. Required when the artifact contains multiple
       records.
   * - ``layout``
     - ``linear`` or ``circular``
     - ``linear``
     - Visual arrangement of annotation tracks.
   * - ``feature_types``
     - List of unique non-empty strings
     - ``[CDS, tRNA, rRNA]``
     - Source feature types selected for plotting. An empty list selects none.
   * - ``group_by``
     - ``none``, ``type``, ``strand``, or ``qualifier:<name>``
     - ``type``
     - Category used for feature colors and legend entries. ``none`` uses one
       category for all selected features.
   * - ``tick_step``
     - Strictly positive integer
     - Automatic
     - Genomic coordinate tick interval in base pairs. Booleans are rejected.

The plot does not accept table viewport policies or ``include_table``. Add a
separate ``bio.annotation_table`` placement when readers need complete feature
details.

Record selection
~~~~~~~~~~~~~~~~

Record identifiers are matched exactly. A multi-record artifact requires an
explicit ``record_id`` for a genome plot; the component does not silently
select its first record.

An explicit identifier must resolve to one record. Missing or ambiguous record
selection is an error rather than an unavailable artifact outcome.

Colors and grouping
~~~~~~~~~~~~~~~~~~~

Grouping controls presentation only:

* ``type`` uses reported feature types.
* ``strand`` uses reported strand categories.
* ``qualifier:function`` uses the supplied ``function`` qualifier.
* Other qualifier names can be selected with ``qualifier:<name>``.

Functional groups are not inferred from gene or product names.

Multiple qualifier values retain their category identity and appear together
in a readable legend label. Features without the selected qualifier use the
``Not supplied`` category and the theme's muted color.

A supplied value literally equal to ``Not supplied`` remains distinct from
a missing qualifier, even though its displayed label is the same.

Arrow direction represents reported strand independently of category color.
Unknown or mixed strands are nondirectional.

Coordinates and ticks
~~~~~~~~~~~~~~~~~~~~~

Feature geometry uses genomic boundary coordinates. Displayed genomic ticks
and feature-location text use one-based labels.

With ``tick_step: 3000``, a 12,000-bp linear record displays candidate ticks at
1, 3000, 6000, 9000, and 12000. Linear plots include the first and last base.
Intervals that would generate more than 1,000 candidate ticks are rejected.

Ticks are fixed genomic positions. Zooming does not automatically choose a
finer interval.

Circular plots suppress nearby tick labels, including the last-base label
when it would crowd the first-base label around the origin.

Linear layout
~~~~~~~~~~~~~

Linear plots provide a horizontal Plotly range slider for selecting a genomic
interval. Horizontal pan and zoom are available; annotation lanes remain
vertically fixed.

Overlapping features occupy separate lanes. Compound features retain separate
parts on their shared lane. Origin-spanning parts appear at opposite ends of
the axis without a connecting line.

Circular layout
~~~~~~~~~~~~~~~

Circular plots place the origin at twelve o'clock, with genomic coordinates
increasing clockwise. Forward arrows point clockwise and reverse arrows
counterclockwise.

Features occupy concentric lanes. Compound parts remain separate, including
parts adjacent to the origin. No connector is drawn across gaps.

Circular layout is a presentation choice, not a topology inference. When the
record does not report circular topology, the component displays a notice.

Circular plots preserve equal axis scaling and support pan and zoom. They do
not provide the linear genomic range slider.

Feature locations
-----------------

.. list-table::
   :header-rows: 1

   * - Location case
     - Plot behavior
   * - Local interval
     - Drawn using its reported nominal coordinates.
   * - Compound location
     - Parts remain separate and associated with one source feature.
       Only the terminal source-order part receives an arrowhead.
   * - Fuzzy endpoint
     - Drawn using nominal coordinates, with an explicit hover explanation.
   * - Remote location
     - Omitted from local plot geometry and counted in an omission notice.
   * - Unknown endpoint
     - Omitted from plot geometry and counted in an omission notice.
   * - Between-base site
     - Retained in the complete table but not drawn as an interval;
       counted in an omission notice.

Plot omission does not remove the source feature from the annotation table.
Joined and ordered parts are not connected by additional lines.

Feature labels and hover
------------------------

In-arrow labels prefer the first non-empty supplied value from ``gene``,
``locus_tag``, then ``product``.

Labels appear only when an initial-view fit estimate permits. They are not
dynamically fitted after zooming. Dense circular tracks may display fewer
labels. Complete identifiers and reported products remain available in hover
and the annotation table.

Feature hover includes:

* Record identifier, source feature index, type, and full formatted location.
* Group label and supplied locus tag, gene, product, and function values.
* Nominal span start and end when all location parts have known endpoints
  in the local coordinate system.
* Feature length when endpoints are known.
* The drawn part's source index and location for compound features.
* Reported translation values, when supplied.

Nominal span start and end describe the minimum and maximum coordinates, not
biological traversal order. Feature length is the sum of location-part lengths,
not the bounding span. An origin-spanning feature can therefore have a large
bounding span but a much smaller feature length.

Reported translations start on a separate hover line and are wrapped.
Each preview is limited to 160 supplied characters, with an explicit
truncation notice when needed. The reported translation length counts supplied
characters, including any terminal stop symbol.

Translations are not computed, normalized, or biologically validated.
Complete reported values remain in the annotation table's qualifier
disclosure.

Output behavior
---------------

.. list-table::
   :header-rows: 1

   * - Situation
     - Behavior
   * - Artifact unavailable
     - The component returns an unavailable outcome with the store's
       explanation.
   * - Wrong artifact format or malformed artifact
     - A format or parsing error is reported, not converted into an
       unavailable result.
   * - No selected drawable features
     - The plot component renders an empty-result explanation and applicable
       omission notices.
   * - Selected grouping qualifier absent
     - Features use the muted ``Not supplied`` category, with an explanatory
       notice.
   * - Undefined sequence content
     - Does not prevent annotation plotting when length and locations are
       usable.
   * - Theme change
     - Updates presentation colors without intentionally resetting the
       reader's viewport or legend state.

Preview
-------

The example report uses synthetic presentation fixtures, not measured
biological data or validated gene models.

It includes a circular record and a linear record with undefined sequence
content. The placements demonstrate overlapping features, strand direction,
origin-spanning compound locations, fuzzy endpoints, missing and multivalued
functional groups, omitted location cases, and reported-translation previews.

Both linear and circular layouts are included. A circular presentation of
the linear record demonstrates the explicit topology notice.

A dimension-selected tab concatenates two explicitly labelled synthetic
presentation artifacts. They are not independent biological samples. The
variant retains the circular record identifier, omits one CDS, and does not
contain the linear record.

The tab demonstrates pooled totals without deduplication, binding provenance,
explicit axis ordering, complete qualifier values, and available artifacts
with no matching record.

.. raw:: html

   <iframe
     src="../../_static/previews/annotation.html"
     title="Annotation component preview"
     loading="lazy"
     style="width: 100%; height: 800px; border: 1px solid #ddd;">
   </iframe>

`Open the example report in a separate page
<../../_static/previews/annotation.html>`_.

:download:`Download source layout.yaml <../../../examples/annotation/layout.yaml>`
