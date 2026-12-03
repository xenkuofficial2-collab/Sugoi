# Testing Sugoi's experimental linked-folder import

This branch contains an experimental patch for local folders on Android 11 and newer. It is not yet device-verified.

## Enable the optional permission

1. Install the test APK only after backing up anything important in your current Sugoi installation.
2. Open Android **Settings**.
3. Go to **Apps → Special app access → All files access** (the exact menu names vary by Android version).
4. Select **Sugoi** and enable **Allow access to manage all files**.
5. Return to Sugoi and use its normal folder-import flow to select a folder stored locally on the phone or an accessible SD card.

The permission is optional. If it is not enabled, or if the selected folder comes from a cloud/remote document provider, Sugoi should retain its original copy-to-staging import behavior.

## What to test

- Import one small test game folder from local shared storage.
- Confirm the import completes and the game appears in the library.
- Launch the game and verify it can read its assets.
- Save progress and confirm the save is written into the original selected folder.
- Close and reopen the game, then verify the save remains.
- Revoke All files access and confirm the source folder is not deleted or damaged.
- Test a cloud-provider folder separately; it should use the old copy fallback.

Do not test first with your only copy of an important game. Keep a backup.

## Important limitations

- This experimental path is for Android's local external-storage provider only; it does not make Google Drive, network shares, or arbitrary SAF providers directly mountable.
- All files access is a sensitive Android permission. Do not enable it unless you understand the broad file access it grants.
- Google Play distribution of apps requesting this permission is restricted by Play policy; this build is intended for controlled sideload testing.
- The CI build is signed with a temporary development key unless stable signing secrets have been configured. Android may reject it as an update over an existing Sugoi install signed with a different key. Do not uninstall the current app until your game data and settings are backed up.
