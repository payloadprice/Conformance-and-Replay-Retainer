# Native integrated module fixtures

All inputs here are synthetic examples authored for this integration. They are
not uploaded IFC projects, live sensor exports or private portfolio documents.
Their exact declarations match the public CIW examples at commit
`e63505fbd1edaaf5a515506d27d0549f52aaf60e`:

| Fixture | Published CIW source |
| --- | --- |
| Acquired dataset | `examples/acquired-dataset/source.json`: three synthetic records, domain `offline_fixture` |
| BIM quantity | `examples/bim-quantity/room.ifc` and `make_source.py`: a constructed 5 × 4 × 3 metre room; IFC author fields are `CIW` |
| Schematic companions | `examples/declared-workloads/schematic-companions.json`: declared scalar quadratic-drag example |
| Geographic context | `examples/workbench/geographic-context.json`: declared example facilities |

The 1,562-byte IFC input has SHA-256
`7407d51c47daded8ac49e1ad0e26137b154aaacd0244134e17c57a5d77c49890`.
Held/refused sources change only the documented synthetic observation policy
or value. Runtime metadata retains source pins, interpreter/dependency identities
and disposable `/tmp` or `/workspace/scratch` checkout paths from the test run.
It contains no credentials or production host bindings. Preserving those paths
keeps the original native content commitments intact; they do not authorize
execution when a workspace is opened.

The original and replay files were emitted by CIW's actual pinned native
provider workflows. `source.json` retains each exact declared input. The
schematic workflow embeds its retained upstream assessment. BIM additionally
retains an unknown-cross-covariance held result and a native invariant rejection.

`fault.json` files are synthetic resealed mutations of the originals:

* schematic companions: changed propagated covariance in native certificate
  and event, with outer identities recomputed;
* BIM quantity: changed posterior raw mean, with outer identities recomputed;
* acquired dataset: changed observation record content, with outer identities
  recomputed.

They must be refused by semantic/native binding checks even though outer
content hashes are internally consistent. Fresh replay is assessed by distinct
occurrences and equal numerical projections, never by copying result IDs.

`geographic-context` contains exact source bytes and a read-only retained view.
There is no execution or replay artifact for that source-only projection.
