# Instructions for agents

## Who opens a pull request

The `main` ruleset requires one approving review from a code owner and has no bypass actors.
[`.github/CODEOWNERS`](.github/CODEOWNERS) names one code owner, @svelderrainruiz, and GitHub does not let a pull
request's author approve it. A pull request opened under that login can therefore never be merged.

- Open every agent pull request as the `ecosystem-laptop-commander` GitHub App, with an installation token for this
  repository (as #97, #99, #103 and #104 were). Never open one with the code owner's own `gh` login.
- If that has already happened, open a replacement pull request as the app from the same branch at the same head, and
  close the first one as superseded with a link to its replacement, so its review history stays readable (#107, #110).
- Anything an agent posts under the code owner's login (a comment, issue, review or pull request body) starts with
  the line `> 🤖 **Posted by the Copilot agent** working for @svelderrainruiz, not written by him.`
