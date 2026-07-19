# Offline Deployment

The repository does not commit prebuilt Python wheels. For Windows offline deployment, generate a local `offline_packages/` bundle with `scripts/package_offline.ps1`. When those wheels match the target Python version, `setup_deploy.bat` installs from the local bundle first.

If the bundle is missing or incompatible, run setup in an online environment or rebuild wheels with the packaging script. Keep Python architecture and version aligned with the wheel filenames.
