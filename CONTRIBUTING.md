# Cómo contribuir

Partí de main actualizado. Usá una rama corta por cambio, por ejemplo
`git switch -c fix/reply-promises`. Si corregís un error, empezá por un test que lo reproduzca.

1. Corré `uv sync --locked`, `uv run pytest`, `uv run ruff check .` y `uv run ruff format --check .`.
2. Revisá los cambios con `git diff`. Agregá solo archivos del cambio con `git add ruta` y revisá `git diff --cached`. Evitá datos de clientes, claves y bases locales.
3. Usá commits pequeños con prefijos `feat:`, `fix:`, `test:`, `docs:` o `ci:`. Un ejemplo es `fix: evitar promesas de escalamiento en la respuesta sugerida`.
4. Subí la rama con `git push -u origin HEAD`. En el pull request explicá el problema, la solución, cómo la probaste y cualquier cambio de contrato. Revisá CI antes de integrar.

## Versiones

Seguimos la convención mayor.menor.parche. Durante la etapa 0.x usamos un parche para correcciones compatibles y un incremento menor para funciones nuevas o cambios incompatibles, que se destacan en CHANGELOG.md. Desde 1.0, un cambio incompatible incrementa la versión mayor.

Al preparar una versión, actualizá la versión en pyproject.toml y CHANGELOG.md, corré `uv lock` y revisá uv.lock. Tras integrar y verificar main, creá una etiqueta anotada, por ejemplo `git tag -a v0.1.1 -m "Correcciones de clasificación"` solo si esa es la versión integrada. Publicala con `git push origin v0.1.1`. Conservá las etiquetas publicadas sin moverlas.
