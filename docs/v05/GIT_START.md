# Starting the private GitHub repository

**Remote repository:** https://github.com/Whitewolf005/God-s-eye

This environment has not accessed or modified that repository. Inspect it on your machine before adding this source; do not run a forced push.

```bash
# Extract the alpha archive outside your old v0.4.1 directory.
cd ~/Downloads/gods-eye-v0.5-alpha1.1
# Verify no real .env or credentials were included.
find . -name '.env' -o -name '*.pem' -o -name '*.p12'

# If the GitHub repository is empty, initialise locally:
git init -b main
git remote add origin https://github.com/Whitewolf005/God-s-eye.git
git add .
git status --short
git diff --cached --stat
# Inspect the staged list manually, then:
git commit -m 'feat: start Gods Eye v0.5 site management foundation'
git push -u origin main
```

If the remote already has commits, **clone it first and merge** the alpha contents into a feature branch, review the diff and open a PR. Never use `git push --force` to overwrite unseen changes.

GitHub authentication is handled through Git Credential Manager or an SSH key stored on your computer. Never paste a PAT, SSH key or secrets in chat. On GitHub, protect `main` and require CI checks before merges.
