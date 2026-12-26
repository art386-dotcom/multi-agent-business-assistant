from business_assistant.security.policy import authorize


def local_tool(name, evidence):
    authorize(name)
    if name != "read_synthetic":
        raise PermissionError("읽기 전용 데모 도구만 노출")
    return {"source": evidence.source, "text": evidence.text, "id": evidence.id}
