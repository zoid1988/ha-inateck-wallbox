"""Navigate the explicit management choice before testing sensor editing."""


async def edit_receiver(hass, result):
    if result.get("step_id") == "receiver_manage":
        return await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "edit_source"}
        )
    return result
