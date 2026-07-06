import flet as ft
import requests
import uuid

class AppState:
    def __init__(self):
        self.server_ip = "192.0.0.0"  # ← замени на свой IP
        self.chats = {}
        self.current_chat_id = None
        self.create_new_chat()

    def create_new_chat(self):
        chat_id = str(uuid.uuid4())
        self.chats[chat_id] = {
            "name": f"Чат {len(self.chats) + 1}",
            "messages": [],
            "system_prompt": "Ты полезный AI ассистент. Отвечай кратко и по делу.",
            "temperature": 0.7,
            "max_tokens": 1024
        }
        self.current_chat_id = chat_id
        return chat_id


def main(page: ft.Page):
    page.title = "LM Studio Messenger"
    page.theme_mode = ft.ThemeMode.DARK
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    state = AppState()

    # --- UI ---
    chat_list_view = ft.ListView(expand=True, spacing=10, auto_scroll=True)
    user_input = ft.TextField(hint_text="Введите сообщение...", expand=True, multiline=True, max_lines=3)

    def update_chat_ui():
        chat_list_view.controls.clear()
        if not state.current_chat_id:
            page.update()
            return

        messages = state.chats[state.current_chat_id]["messages"]
        for i, msg in enumerate(messages):
            is_user = msg["role"] == "user"
            bgcolor = "#37474F" if is_user else "#00695C"

            # Основной блок сообщения
            message_container = ft.Container(
                content=ft.Text(msg["content"], selectable=True),
                padding=12,
                border_radius=12,
                bgcolor=bgcolor,
                width=page.width * 0.75 if page.width else 500,
            )

            # Кнопки действий
            if is_user:
                actions = [
                    ft.IconButton(
                        icon=ft.Icons.EDIT,
                        tooltip="Редактировать",
                        on_click=lambda e, idx=i: page.run_task(edit_message, idx)
                    )
                ]
            else:
                actions = [
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Перегенерировать",
                        on_click=lambda e, idx=i: page.run_task(regenerate_response, idx)
                    )
                ]

            action_row = ft.Row(actions, spacing=2)

            # Полное сообщение
            full_row = ft.Column([message_container, action_row], spacing=4,
                                 horizontal_alignment=ft.CrossAxisAlignment.END if is_user else ft.CrossAxisAlignment.START)

            chat_list_view.controls.append(
                ft.Row([full_row], alignment=ft.MainAxisAlignment.END if is_user else ft.MainAxisAlignment.START)
            )
        page.update()

    # ====================== ГЕНЕРАЦИЯ ОТВЕТА ======================
    async def generate_ai_response():
        chat = state.chats[state.current_chat_id]

        # индикатор загрузки
        loading = ft.ProgressRing(width=20, height=20)
        chat_list_view.controls.append(ft.Row([loading], alignment=ft.MainAxisAlignment.START))
        page.update()

        try:
            url = f"http://{state.server_ip}:1234/v1/chat/completions"
            messages = [{"role": "system", "content": chat["system_prompt"]}] + chat["messages"]

            payload = {
                "messages": messages,
                "temperature": float(chat["temperature"]),
                "max_tokens": int(chat["max_tokens"]),
                "stream": False
            }

            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            ai_reply = response.json()["choices"][0]["message"]["content"]

            chat["messages"].append({"role": "assistant", "content": ai_reply})

        except Exception as ex:
            chat["messages"].append({"role": "assistant", "content": f"❌ Ошибка: {str(ex)}"})

        update_chat_ui()

    # ====================== ОТПРАВКА СООБЩЕНИЯ ======================
    def send_message(e):
        if not user_input.value.strip():
            return
        text = user_input.value.strip()
        user_input.value = ""
        page.update()

        chat = state.chats[state.current_chat_id]
        chat["messages"].append({"role": "user", "content": text})
        update_chat_ui()

        page.run_task(generate_ai_response)

    # ====================== РЕДАКТИРОВАНИЕ ======================
    async def edit_message(msg_index: int):
        chat = state.chats[state.current_chat_id]
        msg = chat["messages"][msg_index]
        if msg["role"] != "user":
            return

        edit_field = ft.TextField(
            value=msg["content"],
            multiline=True,
            min_lines=3,
            max_lines=10,
            expand=True
        )

        def save_edit(e):
            new_text = edit_field.value.strip()
            if new_text:
                msg["content"] = new_text
                # удаляем всё после отредактированного сообщения
                chat["messages"] = chat["messages"][:msg_index + 1]

            dlg.open = False
            update_chat_ui()
            # автоматически генерируем новый ответ
            page.run_task(generate_ai_response)

        dlg = ft.AlertDialog(
            title=ft.Text("Редактировать сообщение"),
            content=edit_field,
            actions=[
                ft.Button("Отмена", on_click=lambda e: setattr(dlg, 'open', False)),
                ft.Button("Сохранить", on_click=save_edit, color=ft.Colors.BLUE)
            ],
            actions_alignment=ft.MainAxisAlignment.END
        )
        page.show_dialog(dlg)

    # ====================== ПЕРЕГЕНЕРАЦИЯ ======================
    async def regenerate_response(msg_index: int):
        chat = state.chats[state.current_chat_id]
        if chat["messages"][msg_index]["role"] != "assistant":
            return

        # удаляем это сообщение и всё после него
        chat["messages"] = chat["messages"][:msg_index]
        update_chat_ui()

        # генерируем новый ответ
        await generate_ai_response()

    # ====================== НАСТРОЙКИ ======================
    def open_settings(e):
        chat = state.chats[state.current_chat_id]
        ip_field = ft.TextField(label="IP сервера LM Studio", value=state.server_ip)
        sys_prompt_field = ft.TextField(label="Системный промпт", multiline=True, value=chat["system_prompt"])
        temp_slider = ft.Slider(min=0.0, max=2.0, divisions=20, label="Температура: {value}", value=chat["temperature"])
        tokens_field = ft.TextField(label="Макс. токенов", keyboard_type=ft.KeyboardType.NUMBER, value=str(chat["max_tokens"]))

        def save_settings(e):
            state.server_ip = ip_field.value
            chat["system_prompt"] = sys_prompt_field.value
            chat["temperature"] = temp_slider.value
            chat["max_tokens"] = int(tokens_field.value)
            dlg.open = False
            page.update()

        dlg = ft.AlertDialog(
            title=ft.Text("Настройки"),
            content=ft.Column([ip_field, sys_prompt_field, ft.Text("Температура:"), temp_slider, tokens_field], tight=True),
            actions=[ft.Button("Сохранить", on_click=save_settings)]
        )
        page.show_dialog(dlg)

    # ====================== БОКОВОЕ МЕНЮ ======================
    drawer = ft.NavigationDrawer(controls=[])
    page.drawer = drawer

    async def open_drawer_menu(e):
        await page.show_drawer()

    async def switch_chat(e, chat_id):
        state.current_chat_id = chat_id
        await page.close_drawer()
        update_chat_ui()
        update_drawer()

    async def new_chat_click(e):
        state.create_new_chat()
        await page.close_drawer()
        update_chat_ui()
        update_drawer()

    def update_drawer():
        drawer.controls.clear()
        drawer.controls.append(ft.Container(height=20))
        drawer.controls.append(ft.Button("➕ Новый чат", on_click=lambda e: page.run_task(new_chat_click, e), width=250))
        drawer.controls.append(ft.Divider())
        for cid, cdata in state.chats.items():
            btn = ft.ListTile(
                title=ft.Text(cdata["name"]),
                on_click=lambda e, idx=cid: page.run_task(switch_chat, e, idx),
                selected=(cid == state.current_chat_id)
            )
            drawer.controls.append(btn)
        page.update()

    # ====================== СБОРКА ======================
    page.appbar = ft.AppBar(
        leading=ft.IconButton(ft.Icons.MENU, on_click=open_drawer_menu),
        title=ft.Text("LM Studio Chat"),
        actions=[ft.IconButton(ft.Icons.SETTINGS, on_click=open_settings)]
    )

    input_row = ft.Row(
        [user_input, ft.IconButton(icon=ft.Icons.SEND, on_click=send_message, icon_color=ft.Colors.BLUE)],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN
    )

    page.add(
        chat_list_view,
        ft.Container(content=input_row, padding=10, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
    )

    update_drawer()
    update_chat_ui()


if __name__ == "__main__":
    ft.run(main)