# The Windows images of the host lane and of the guest lane

Two Windows container images are published from this repository, `ghcr.io/svelderrainruiz/ecosystem/windows-host` and
`ghcr.io/svelderrainruiz/ecosystem/windows-guest`, each tagged `sha-<full sha of the commit it was built from>`. They
carry no payload: an image holds the pinned base of its build line and one script, the self-check `verify.ps1`. The
installer's files are copied into the `host` image at run time, never baked into it (the distribution plan,
[ecosystem-ops `runbooks/windows-distribution-plan.md`](https://github.com/svelderrainruiz/ecosystem-ops/blob/main/runbooks/windows-distribution-plan.md),
section 5). The material is:

| Path | What it is |
| --- | --- |
| `docker/windows/images.json` | the pinned facts: the base of each role by digest, the hosted runner of each build line, the least free space of each place, and `laptop_runner`, `null` while no self-hosted runner is registered on this repository |
| `docker/windows/host/Dockerfile`, `docker/windows/guest/Dockerfile` | the two images, built from the context `docker/windows` |
| `docker/windows/verify.ps1` | the entrypoint of both: prints one JSON line (role, base, OS build, user, PowerShell version) and exits 1 without the role or the base |
| `tools/windows_image.py` | the plans, the checks and the receipts (standard library only); every refusal is one line `windows-image: <reason>` |
| `.github/workflows/windows-image-publish.yml` | publishes the selected role(s) on the chosen place and hands each receipt to the verification workflow |
| `.github/workflows/windows-image-verify.yml` | pulls a published digest on a place and verifies it there; also runs on its own dispatch |
| `tests/test_windows_image.py`, `tests/test_windows_image_workflows.py` | the tests of the tool and of the rules of the workflows and of the material |

| Role | Build line | Base | Hosted runner |
| --- | --- | --- | --- |
| `host` | the laptop host, the Server 2025 runner, the installer's container | `mcr.microsoft.com/windows/servercore` `ltsc2025`, pinned by digest | `windows-2025` |
| `guest` | the guest proofs, the LabVIEW runtime image, the Server 2022 runner | `mcr.microsoft.com/windows/servercore` `ltsc2022`, pinned by digest | `windows-2022` |

An image is labelled `io.ecosystem.role`, `io.ecosystem.revision` (the full sha), `io.ecosystem.base` (the digest of the
base) and `org.opencontainers.image.source`; a check refuses an image whose labels differ from the plan.

## 1. Publish and verify on Actions

Both workflows run on the operator's dispatch only; nothing runs on a push. The first publication of an image is the
operator's decision (policy action `publication.first` of ecosystem-ops): opening the workflow dispatches nothing.

1. Open `Actions`, then `Windows image publication`, then `Run workflow`. Choose `role` (`host`, `guest` or `both`) and
   `where` (`hosted`: the hosted runner of the role's build line, billed; `laptop`: refused while `laptop_runner` is
   `null`, see section 2). Run it on the commit to publish.
2. The `plan` job reads the matrix from `tools/windows_image.py`; each `publish` job pulls the pinned base, builds the
   image, pushes it under `sha-<sha>`, checks it against the plan (`check-publish`) and uploads its receipt
   `windows-image-publish-<role>.json`. The step summary holds the report line
   `WINIMG-PUBLICATION | role=… | place=… | image=… | tag=… | digest=… | base=…`.
3. The `collect` job reads the receipts; each `verify` job (a call of `Windows image verification`) pulls the image by
   its digest on the place it was published and runs its self-check in a container with no network, no port, no
   privilege and no mount. Its receipt is `windows-image-verify-<place>.json`, its report line starts
   `WINIMG-VERIFICATION |`.

To verify an older digest again, dispatch `Windows image verification` with the role, the digest from a publication
receipt and the place (`hosted`, `laptop` or `both`).

The token of each job reaches docker through a temporary configuration folder (`DOCKER_CONFIG` under `RUNNER_TEMP`),
deleted at the end of the job. A job stops before it pulls when the drive of docker holds less free space than
`hosted_free_gb_min` (20 GB) or `laptop_free_gb_min` (25 GB) GB. The receipts and the report lines hold metadata only.

## 2. Pull and verify on the laptop by hand

No self-hosted runner is registered on this repository (`laptop_runner` is `null`), so no workflow runs on the laptop.
The laptop pulls a published image on its own engine and verifies it with the same check. In a PowerShell 7 at the top
of a checkout of the published commit, with the digest from the receipt of the publication:

```powershell
$image = 'ghcr.io/svelderrainruiz/ecosystem/windows-host@sha256:<64 hex digits>'
docker pull $image                       # log in first by hand (docker login ghcr.io) when the package is not public
docker image inspect $image | Set-Content -LiteralPath "$env:TEMP\eco-inspect.json" -Encoding utf8
docker run --rm --network none --label ecosystem.proof=1 $image | Set-Content -LiteralPath "$env:TEMP\eco-run.txt" -Encoding utf8
$env:IMAGE_OWNER = 'svelderrainruiz'; $env:IMAGE_REPOSITORY = 'ecosystem'; $env:IMAGE_ROLE = 'host'
$env:IMAGE_PLACE = 'laptop'; $env:IMAGE_DIGEST = 'sha256:<the same 64 hex digits>'
$env:IMAGE_INSPECT = "$env:TEMP\eco-inspect.json"; $env:IMAGE_RUN = "$env:TEMP\eco-run.txt"
$env:IMAGE_RECEIPT = "$env:TEMP\eco-verify.json"
python tools\windows_image.py check-verify
```

The last command prints `WINIMG-VERIFICATION | role=host | place=laptop | … | run=ok` and exits 0, or prints
`windows-image: <reason>` and exits 1. The container prints one JSON line such as
`{"role":"host","base":"sha256:…","os_build":"10.0.26100.1","user":"ContainerAdministrator","powershell":"7.4"}`.
The tool never reads the docker configuration: a login by hand is the operator's own. The image stays on the laptop's
disk after the check (`docker image rm <image>` removes it).

Registering a self-hosted runner on this repository turns the laptop into a workflow place: set `laptop_runner` in
`docker/windows/images.json` to the runner's labels (for example `["self-hosted", "laptop-local"]`), open a pull request
for that change, and the `laptop` options of both workflows work. The workflows then use the job's token, never a login
by hand.

## 3. Change a base

A base changes in two places that a test holds equal: `base` of the role in `docker/windows/images.json` and the `FROM`
line and the `ARG BASE_DIGEST` default of `docker/windows/<role>/Dockerfile`. Take the digest from
`docker pull mcr.microsoft.com/windows/servercore:<tag>` (the `Digest:` line of its output), never a moving tag alone.
Build the image locally first (section 4), then open the pull request; the publication follows on the dispatch.

## 4. Build an image locally

A local build checks the material without publishing anything. On a Windows engine with the base of the role pulled:

```powershell
docker build --file docker/windows/host/Dockerfile --tag ecosystem-windows-host:local docker/windows
docker run --rm --network none --label ecosystem.proof=1 ecosystem-windows-host:local
docker image rm ecosystem-windows-host:local
```

The second command prints the JSON line of the self-check and exits 0. The tag `:local` stays on the laptop's engine:
nothing pushes it.

## 5. Roll back

An image is immutable by digest: rolling back is pulling the digest of an earlier publication (a receipt or the step
summary of an earlier run names it) and verifying it as in section 2. A commit that reverts the material does not remove
a published image; removing one is the operator's decision on the package page of the registry.

## 6. When a run fails

| Line | Cause and the way out |
| --- | --- |
| `windows-image: the laptop has no self-hosted runner pinned …` | the `laptop` place was chosen while `laptop_runner` is `null`: choose `hosted`, or pull and verify by hand (section 2) |
| `the drive of docker holds … GB free; this place needs … GB` | the free-space gate stopped the job before it pulled: free the drive, or lower the limit in `images.json` on a pull request |
| `docker login failed` | the job's token could not log in to `ghcr.io`: the package settings of the repository, or the permissions of the workflow (`packages: write` to publish, `packages: read` to verify) |
| `the published image differs from the plan` / `the pulled image differs from what the publication named` | the receipt of the check names the labels that differ: read the step summary and the uploaded receipt |
| `no receipt of a publication was found` | no publish job reached its receipt: read the publish jobs; nothing is verified |
