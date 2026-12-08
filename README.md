# fork-sync

Daily GitHub Actions job that keeps the murikbmx forks up to date.

- **`repos.xml` is the only list of forks** the job touches. One line per fork:
  ```xml
  <project name="murikbmx/android_art" revision="lineage-24.0" />
  <project name="murikbmx/android_kernel_xiaomi_sm8150" revision="17.0-ksu" upstream="17.0" />
  ```
  `revision` is our branch, `upstream` the parent branch (omit when it has the same name). The parent repo is the fork's parent on GitHub.
- Same branch name: `merge-upstream` (merge or fast-forward, never force).
- Different name: the parent branch is merged into ours on the server, via a temporary `fork-sync/*` branch.
- Forks with a `LineageOS/*` parent and a `gmscompat` branch: `lineage-24.0` is merged into `gmscompat`.
- Watches the AOSP tag that LineageOS pins vs. the `murikbmx/android` manifest; when it changes, AOSP-based gmscompat forks need a manual merge.
- Conflicts open an issue labelled `sync-conflict` (one per problem, commented on repeat, closed automatically when the sync succeeds again).

Runs daily, on every push to `main` that changes `repos.xml`, and manually: Actions → Fork sync → Run workflow (optional dry run), or `gh workflow run sync.yml -R murikbmx/fork-sync -f dry_run=true`.
Secret `FORK_SYNC_TOKEN`: fine-grained PAT, Contents read/write on the forks.
