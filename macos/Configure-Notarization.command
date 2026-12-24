#!/bin/zsh
set -eu
echo 'Optional Apple Developer Program setup for signing releases.'
echo 'Your app-specific password goes directly to Apple notarytool and the Mac Keychain.'
if ! security find-identity -v -p codesigning | grep -q 'Developer ID Application:'; then
    echo 'First add a Developer ID Application certificate in Xcode Settings, under Accounts.'
    exit 1
fi
read 'apple?Apple account email: '
read 'team?Developer Team ID: '
xcrun notarytool store-credentials mnfz-notary --apple-id "$apple" --team-id "$team"
