# escape=`
# The guest-line image: the servercore build line of the guest proofs, of the LabVIEW runtime image and of the Server
# 2022 runner (ltsc2022), pinned by digest; the host line is docker/windows/host/Dockerfile.
# Built by .github/workflows/windows-image-publish.yml (context docker/windows); the entrypoint is the self-check
# verify.ps1. The base changes here and in docker/windows/images.json together (a test holds both equal).
FROM mcr.microsoft.com/windows/servercore@sha256:f1a914079973258061ddbc95a9af579eab2ee252a6fddb254b1be5d769761acd
ARG ROLE=guest
ARG BASE_DIGEST=sha256:f1a914079973258061ddbc95a9af579eab2ee252a6fddb254b1be5d769761acd
ENV ECOSYSTEM_ROLE=${ROLE} ECOSYSTEM_BASE=${BASE_DIGEST}
USER ContainerAdministrator
WORKDIR C:\ecosystem
COPY verify.ps1 C:\ecosystem\verify.ps1
ENTRYPOINT ["powershell", "-NoProfile", "-NonInteractive", "-File", "C:\\ecosystem\\verify.ps1"]
