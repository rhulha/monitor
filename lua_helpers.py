import requests
from moonpie import LuaInterpreter
from moonpie.lua_object import LuaTable, LuaString, LuaNumber, LuaBoolean, LuaNil, LuaFunction


def python_to_lua(obj):
    if obj is None:
        return LuaNil()
    if isinstance(obj, bool):
        return LuaBoolean(obj)
    if isinstance(obj, (int, float)):
        return LuaNumber(float(obj))
    if isinstance(obj, str):
        return LuaString(obj)
    if isinstance(obj, list):
        table = LuaTable()
        for i, item in enumerate(obj, 1):
            table.set(LuaNumber(i), python_to_lua(item))
        return table
    if isinstance(obj, dict):
        table = LuaTable()
        for k, v in obj.items():
            table.set(LuaString(str(k)), python_to_lua(v))
        return table
    return LuaNil()


def lua_to_python(val):
    if isinstance(val, LuaNil):
        return None
    if isinstance(val, LuaBoolean):
        return val.value
    if isinstance(val, LuaNumber):
        return val.value
    if isinstance(val, LuaString):
        return val.value
    if isinstance(val, LuaTable):
        if val.array_part:
            return [lua_to_python(v) for v in val.array_part]
        return {k: lua_to_python(v) for k, v in val.hash_part.items()}
    return None


def lua_value_to_string(val):
    if isinstance(val, LuaNil):
        return "nil"
    if isinstance(val, LuaBoolean):
        return "true" if val.value else "false"
    if isinstance(val, LuaNumber):
        return str(val.value)
    if isinstance(val, LuaString):
        return val.value
    if isinstance(val, LuaTable):
        return str(lua_to_python(val))
    return str(val)


def create_print_handler(logs, verbose=False):
    def print_handler(*args):
        output = "\t".join(lua_value_to_string(arg) for arg in args)
        logs.append(output)
        if verbose:
            print(f"  [Lua print] {output}")
        return LuaNil()
    return print_handler


def create_http_request_handler(method, timeout, verbose=False, request_counter=None):
    def handler(*args):
        if request_counter is not None:
            request_counter[0] += 1
            request_num = request_counter[0]
        else:
            request_num = None

        url = args[0].value if args else ""
        headers = lua_to_python(args[1]) if len(args) > 1 else {}
        payload = lua_to_python(args[2]) if len(args) > 2 else None

        if verbose and request_num:
            print(f"\n[Request #{request_num}] {method} {url}")
            if headers:
                print(f"  Headers: {list(headers.keys())}")
            if payload:
                print(f"  Payload: {str(payload)[:100]}...")

        try:
            from datetime import datetime, timezone
            start = datetime.now(timezone.utc)
            resp = requests.request(
                method=method,
                url=url,
                headers=headers or {},
                json=payload,
                timeout=timeout
            )
            elapsed = (datetime.now(timezone.utc) - start).total_seconds() * 1000

            if verbose and request_num:
                print(f"  Status: {resp.status_code} ({elapsed:.0f}ms)")

            try:
                body = resp.json() if resp.text else {}
            except:
                body = resp.text

            result = LuaTable()
            result.set(LuaString("body"), python_to_lua(body))
            result.set(LuaString("status"), LuaNumber(resp.status_code))
            return result

        except requests.exceptions.Timeout:
            if verbose:
                print(f"  ERROR: Timeout after {timeout}s")
            result = LuaTable()
            result.set(LuaString("body"), LuaNil())
            result.set(LuaString("status"), LuaNumber(0))
            result.set(LuaString("error"), LuaString("timeout"))
            return result

        except requests.exceptions.ConnectionError as e:
            if verbose:
                print(f"  ERROR: Connection error - {e}")
            result = LuaTable()
            result.set(LuaString("body"), LuaNil())
            result.set(LuaString("status"), LuaNumber(0))
            result.set(LuaString("error"), LuaString("connection error"))
            return result

        except Exception as e:
            if verbose:
                print(f"  ERROR: {e}")
            result = LuaTable()
            result.set(LuaString("body"), LuaNil())
            result.set(LuaString("status"), LuaNumber(0))
            result.set(LuaString("error"), LuaString(str(e)))
            return result

    return handler


def setup_lua_environment(interpreter, timeout, logs, verbose=False, request_counter=None):
    print_handler = create_print_handler(logs, verbose)
    interpreter.global_env.define("print", LuaFunction([], print_handler, interpreter.global_env, True))

    for method in ["GET", "POST", "PUT", "DELETE"]:
        http_handler = create_http_request_handler(method, timeout, verbose, request_counter)
        interpreter.global_env.define(method.lower(), LuaFunction([], http_handler, interpreter.global_env, True))
