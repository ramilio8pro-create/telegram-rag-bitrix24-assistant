import unittest

from telegram_rag_bitrix24.documentation import _PageParser


class DocumentationTests(unittest.TestCase):
    def test_default_crawl_has_no_hidden_page_limit(self):
        from telegram_rag_bitrix24.documentation import DocumentationCrawler

        self.assertIsNone(DocumentationCrawler("https://example.test/").max_pages)

    def test_normalizer_keeps_document_file_urls(self):
        from telegram_rag_bitrix24.documentation import DocumentationCrawler

        crawler = DocumentationCrawler("https://example.test/")
        self.assertEqual(crawler._normalize("https://example.test/api/index.html#method"), "https://example.test/api/index.html")

    def test_parser_removes_scripts_and_collects_links(self):
        parser = _PageParser()
        parser.feed('<html><title>API</title><script>bad()</script><body>Hello <b>REST</b><a href="/crm">CRM</a></body></html>')
        self.assertEqual(parser.title.strip(), "API")
        self.assertIn("Hello REST CRM", parser.text)
        self.assertNotIn("bad", parser.text)
        self.assertEqual(parser.links, ["/crm"])
