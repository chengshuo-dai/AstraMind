# Offline Deployment

The repository can include prebuilt Python wheels under `offline_packages/` for Windows deployment. When those wheels match the target Python version, `setup_deploy.bat` installs from the local bundle first.

If the bundle is missing or incompatible, run setup in an online environment or rebuild wheels with `package_wheels.bat`. Keep Python architecture and version aligned with the wheel filenames.
