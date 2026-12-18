import ipaddress
import socket
from urllib.parse import urlparse

import trafilatura as tf
from langchain_core.tools import tool


def _is_public_http_url(url: str) -> bool:
  """Allow only http(s) URLs that resolve to public addresses.

  This keeps the page reader from being used as an SSRF primitive against
  localhost, private networks, or link-local metadata services.
  """
  if not isinstance(url, str) or len(url) > 2048:
    return False

  parsed = urlparse(url)
  if parsed.scheme not in {"http", "https"} or not parsed.hostname:
    return False

  host = parsed.hostname.lower()
  if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
    return False

  try:
    addresses = {
      info[4][0]
      for info in socket.getaddrinfo(
        host,
        parsed.port or (443 if parsed.scheme == "https" else 80),
        proto=socket.IPPROTO_TCP,
      )
    }
  except socket.gaierror:
    return False

  if not addresses:
    return False

  for address in addresses:
    try:
      if not ipaddress.ip_address(address.split("%")[0]).is_global:
        return False
    except ValueError:
      return False
  return True


@tool
def extractTextFromPage(url:str):
  """This extract Text from a webpage link
  Args:
    url:str -> the link of that page
  return:
    text:str -> extracted texts
  """

  if not _is_public_http_url(url):
    return "Error: only public http(s) URLs can be fetched."

  fetch_url = tf.fetch_url(url)
  if not fetch_url:
    return "Error: could not download the page."

  text = tf.extract(fetch_url)
  return text or "Error: no readable text found on the page."
