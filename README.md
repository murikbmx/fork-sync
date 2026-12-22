# fork-sync: GrapheneOS

Keeps the forks of my GrapheneOS build (Pixel 8) up to date. The LineageOS forks are handled by the `main` branch.

- **`repos.xml`** lists the forks, their place in the source tree and how each one is updated.
- `sync="release"`: the latest stable GrapheneOS release tag is merged into our branch `17-qpr2-murikbmx`. Never forced.
- When all of them have the release, [`platform_manifest`](https://github.com/murikbmx/platform_manifest/tree/17-qpr2-murikbmx) is regenerated for it. After a conflict it stays on the previous release.
- Conflicts open an issue labelled `sync-conflict`, closed automatically once the sync succeeds.
- `sync="manual"` forks and the kernel sources (`kernel_pixel`, `kernel_common-6.18`) are not touched: GrapheneOS rewrites the kernel history, so our commits have to be moved by hand.

Run it:

```
gh workflow run sync.yml -R murikbmx/fork-sync --ref graphene                      # sync
gh workflow run sync.yml -R murikbmx/fork-sync --ref graphene -f dry_run=true      # only report
gh workflow run sync.yml -R murikbmx/fork-sync --ref graphene -f check_token=true  # test the token
```

`FORK_SYNC_TOKEN` needs Contents read/write on the forks in `repos.xml` and on `platform_manifest`.

## Как обновить сборку

1. Запустить синхронизацию (команда выше) и посмотреть, нет ли issue `sync-conflict`. Конфликт исправить по инструкции в issue и запустить ещё раз.
2. На компьютере запустить [`build_release.sh`](https://github.com/murikbmx/vendor_murikbmx/blob/17-qpr2-murikbmx/build_release.sh): `repo sync`, adevtool, сборка, подпись, проверка. Готовые файлы и инструкция окажутся в `/mnt/build/graphene-releases/НОМЕР`.
3. Установить `shiba-ota_update-НОМЕР.zip` через recovery (`adb sideload`), данные сохраняются.

Ядро: перенести наши коммиты на новую ветку GrapheneOS в `kernel_common-6.18` и `kernel_pixel`, собрать `./build_shusky.sh`, положить результат в `device_google_pixel-kernels_6.18`.
