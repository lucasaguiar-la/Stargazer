"""Use cases shared by the API and the collector.

A service reads the database through db/, applies the pure rules of core/ and returns
plain data. The API routers only validate the request, call a service and shape the
answer, so the rules here can be tested without HTTP.
"""
