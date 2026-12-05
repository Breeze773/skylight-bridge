class SkylightClient:

    def __init__(self, skylight, frame_id, list_id):
        self.skylight = skylight
        self.frame_id = frame_id
        self.list_id = list_id

    async def get_control_states(self):
        control_list = await self.skylight.get_list(
            self.frame_id,
            self.list_id
        )

        return {
            str(item.id): item.completed
            for item in control_list.items
            if isinstance(item.completed, bool)
        }