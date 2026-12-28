import asyncio
from getpass import getpass
from pyskylight import PasswordAuth, Skylight

FRAME_ID = "5483692"
LIST_ID = "8671214"


async def main():
    email = input("Skylight email: ")
    password = getpass("Skylight password: ")

    async with Skylight(PasswordAuth(email, password)) as skylight:

        control_list = await skylight.get_list(
            FRAME_ID, LIST_ID
        )

        print(f"\nList: {control_list.label}")
        print(f"List ID: {control_list.id}")
        print(f"Number of items: {len(control_list.items)}")

        for item in control_list.items:
            print("\n-------------------------")
            print(f"Item ID:   {item.id}")
            print(f"Label:     {item.label}")
            print(f"Status:    {item.status}")
            print(f"Completed: {item.completed}")


if __name__ == "__main__":
    asyncio.run(main())