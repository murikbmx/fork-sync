# fork-sync

Daily GitHub Actions job that keeps the murikbmx LineageOS forks up to date.

- Fork list is read from the `murikbmx/android` manifest (`default.xml`, `snippets/*.xml`, and the `gmscompat` branch), so new forks are picked up automatically.
- Forks whose parent is `LineageOS/*`: `merge-upstream` on `lineage-24.0` (merge or fast-forward, never force).
- Forks with a `gmscompat` branch: `lineage-24.0` is merged into it on the server.
- Watches the AOSP tag that LineageOS pins; when it changes, the AOSP-based gmscompat forks need a manual merge.
- Conflicts open an issue labelled `sync-conflict` (one per problem, commented on repeat, closed automatically when the sync succeeds again).
- Extra forks with a non-LineageOS parent are listed in `extra-repos.xml` (`<project name="murikbmx/<repo>" revision="<branch>" upstream="<parent branch>" />`, `upstream` optional):
  - same branch name as the parent: `merge-upstream`;
  - different name (e.g. kernel `17.0-ksu` ← crDroid `17.0`): server-side merge via a temporary `fork-sync/*` branch.
- Other forks with a non-LineageOS parent (TheMuppets) or no parent are skipped. `gboard` updates itself with its own workflow.

Runs daily, on every push to `main` that changes `extra-repos.xml`, and manually: Actions → Fork sync → Run workflow (optional dry run), or `gh workflow run sync.yml -R murikbmx/fork-sync -f dry_run=true`.
Secret `FORK_SYNC_TOKEN`: fine-grained PAT, Contents read/write on the forks.
