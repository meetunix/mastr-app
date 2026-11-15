# Release a new version


0. Merge changes into main
1. Update the version Number in pyproject.toml
2. Update the Helm Chart version in helm/mastr-app/Chart.yaml
3. Commit the changes!
4. `uv lock -U`
5. Tag the commit
6. Push the changes