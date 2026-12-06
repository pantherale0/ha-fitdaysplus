# Fitdays+

Fitdays+ is a Home Assistant integration for compatible Fitdays Bluetooth kitchen scales. It reads the scale locally over Bluetooth; no Fitdays cloud account is used.

The integration discovers scales advertising the Bluetooth name `MY_SCALE` or service UUID `0000ffb0-0000-1000-8000-00805f9b34fb`.

## Features

- Live weight and battery sensors
- Tare and confirm controls
- Stack weighing, including an event for the scale's physical confirm button
- Food selection and food-weighing controls
- Services for managing the scale's custom food catalog

See [`examples/`](examples/) for automation and service examples.

## Installation

This repository is not yet in the default Marketplace/HACS catalog. Until it is, add it as a custom repository.

### Home Assistant 2026.11 and newer

1. Open **Settings → Marketplace** and select **Add from link**.
2. Add `pantherale0/ha-fitdaysplus` and select **Integration** if asked for a type.
3. Open the repository in Marketplace and install it. Connect a GitHub account if Home Assistant prompts you to do so.

### Home Assistant 2026.6.4 through 2026.10

1. In HACS, open **Integrations → Custom repositories**.
2. Add `https://github.com/pantherale0/ha-fitdaysplus` with category **Integration**.
3. Find Fitdays+ in HACS and download it.

Restart Home Assistant if prompted. The minimum supported Home Assistant version is 2026.6.4.

## Setup

Make sure Home Assistant's Bluetooth adapter or a Bluetooth proxy is in range of the scale. Wake the scale so it advertises, then go to **Settings → Devices & services → Add integration** and select **Fitdays+** if it has not already been discovered. Confirm the discovered scale to finish setup.

## Examples and services

The [`examples/`](examples/) directory includes automations and service examples. Services such as `fitdays_plus.add_food`, `fitdays_plus.start_food_weigh`, and `fitdays_plus.stop_food_weigh` use the scale's Home Assistant device ID. In the UI, select the device; in YAML, replace `REPLACE_DEVICE_ID` with its ID.

Stack weighing counts the physical confirm button on the scale; pressing the Home Assistant Confirm button does not add a stack entry.

## Brand artwork

The integration icon is the Fitdays app icon by GUANGDONG ICOMON TECHNOLOGY CO., LTD, sourced from the [Fitdays App Store listing](https://apps.apple.com/cn/app/fitdays/id1614587585). The artwork is trademarked by its owner and is not covered by this repository's MIT license.
