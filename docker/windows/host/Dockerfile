# escape=`
# The host-line image: the servercore build line of the laptop host and of the Server 2025 runner (ltsc2025), pinned by
# digest; the guest line is docker/windows/guest/Dockerfile.
# Built by .github/workflows/windows-image-publish.yml (context docker/windows); the entrypoint is the self-check
# verify.ps1. The base changes here and in docker/windows/images.json together (a test holds both equal).
FROM mcr.microsoft.com/windows/servercore@sha256:a43c2d41a3d6e940dec865731e2f5db5c3e03f705f5300ef0b5817d3e01ecfb1
ARG ROLE=host
ARG BASE_DIGEST=sha256:a43c2d41a3d6e940dec865731e2f5db5c3e03f705f5300ef0b5817d3e01ecfb1
ENV ECOSYSTEM_ROLE=${ROLE} ECOSYSTEM_BASE=${BASE_DIGEST}
USER ContainerAdministrator
WORKDIR C:\ecosystem
COPY verify.ps1 C:\ecosystem\verify.ps1
ENTRYPOINT ["powershell", "-NoProfile", "-NonInteractive", "-File", "C:\\ecosystem\\verify.ps1"]
