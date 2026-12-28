"""Douyin domestic release channel. The Play variant is intentionally a separate policy."""
from module_ci.contract import serve
from ci import douyin

APPS = {'douyin': douyin}

if __name__ == '__main__':
    serve(APPS)
