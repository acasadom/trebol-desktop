# Release notes

One file per release, `v<VERSION>.md`, written in the pull request that sets `VERSION` (and the same version in `build.zig.zon`) and before the tag:
`release.yml` refuses a tag without its notes and uses the file as the GitHub release's text.
