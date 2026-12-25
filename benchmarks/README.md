# Benchmarks

Sondas locais que dependem de APIs internas e de um adaptador WGPU
offscreen. Não formam uma suíte automatizada.

```sh
poetry run python benchmarks/materials.py <ifc> Batched
poetry run python benchmarks/materials.py <ifc> BySurface
poetry run python benchmarks/interactive.py <ifc> <report.json>
poetry run python benchmarks/lifetime.py --walls 400
poetry run python benchmarks/picking.py --walls 256
```

`compare.py` usa `resource` e foi escrito para Linux. `summary.py`
compara pares de relatórios com os prefixos fixos `C20` e `ISS`, seguindo
a convenção `<prefixo>-interactive.json`, `<prefixo>-by-surface.json` e
`<prefixo>-batched.json`.
