# Fitdays+ examples

Copy these into Home Assistant (`Settings → Automations & scenes → Create`, or a [package](https://www.home-assistant.io/docs/configuration/packages/)). They assume the scale’s device name is **MY_SCALE**, which produces entity IDs like `sensor.my_scale_weight`. Rename them to match **Developer tools → States**.

Services that take a device (`fitdays_plus.add_food`, `start_food_weigh`, …) need the scale’s **device id**. In YAML, replace `REPLACE_DEVICE_ID`. In the UI, pick the Fitdays+ device from the selector.

| Entity | Role |
| --- | --- |
| `sensor.my_scale_weight` | Live plate weight (g) |
| `sensor.my_scale_stacked_weight` | Confirmed bowl total while stack weigh is on, otherwise `unknown` |
| `switch.my_scale_stack_weigh` | Virtual stacked weigh mode |
| `button.my_scale_tare` | Tare |
| `event.my_scale_on_device_confirm` | Front-panel ✓ |
| `select.my_scale_food` | Start food-weigh for a stored food |
| `select.my_scale_unit` | Display unit (`g`, `ml`, …) |

Stack weigh only counts the physical ✓ on the scale, not the Confirm button in Home Assistant.
