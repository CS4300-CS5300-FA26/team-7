from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from crate.forms import DeleteAccountForm

User = get_user_model()


# ============ Delete Account Tests ==============

class DeleteAccountTests(TestCase):
    # Account setup for tests
    def setUp(self):
        self.username = 'tester'
        self.password = 'testpass123!'
        self.user = User.objects.create_user(
            username=self.username, password=self.password
        )
        self.client.login(username=self.username, password=self.password)
        self.account_url = reverse('my_account')
        self.delete_url = reverse('delete_account')

    # helper function for the form submission
    def post_delete(self, username, password, confirm=True, **kwargs):
        data = {
            'username': username,
            'password': password,
        }
        # an unchecked checkbox is simply not sent by the browser
        if confirm:
            data['confirm'] = 'on'
        return self.client.post(self.delete_url, data, **kwargs)

    # Helper: true if the user still exists in the database
    def user_exists(self):
        return User.objects.filter(pk=self.user.pk).exists()

    # Access
    def test_login_required(self):
        self.client.logout()
        response = self.post_delete(self.username, self.password)
        # passes if redirected to login
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url)
        # passes if the account was not deleted
        self.assertTrue(self.user_exists())

    # Scenario 1: initiating account deletion
    def test_account_page_shows_delete_account_button(self):
        response = self.client.get(self.account_url)
        self.assertEqual(response.status_code, 200)
        # passes if the button is on the page
        self.assertContains(response, 'Delete Account')

    def test_delete_form_has_username_password_and_checkbox(self):
        response = self.client.get(self.account_url)
        self.assertEqual(response.status_code, 200)
        # passes if the page includes the delete form
        self.assertIsInstance(response.context['delete_form'], DeleteAccountForm)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'name="confirm"')
        self.assertContains(response, 'type="checkbox"')

    # Scenario 2: confirming deletion successfully
    def test_account_deleted_and_redirected(self):
        response = self.post_delete(self.username, self.password)
        # passes if taken to the home page
        self.assertRedirects(
            response, reverse('home'), fetch_redirect_response=False
        )
        # passes if the user is gone from the database
        self.assertFalse(self.user_exists())

    # Scenario 3: deletion with incorrect credentials
    def test_wrong_password_not_deleted_and_shows_error(self):
        response = self.post_delete(self.username, 'wrongpass')
        # passes if the form is re-shown with a 400
        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.user_exists())
        # passes if the password error is shown
        self.assertContains(
            response, 'That password is incorrect.', status_code=400
        )

    def test_wrong_username_not_deleted_and_shows_error(self):
        response = self.post_delete('wronguser', self.password)
        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.user_exists())
        # passes if the username error is shown
        self.assertContains(
            response, 'Enter your username to confirm.', status_code=400
        )

    # Extra: confirmation checkbox is required
    def test_unchecked_checkbox_not_deleted(self):
        response = self.post_delete(
            self.username, self.password, confirm=False
        )
        # passes if rejected even with correct credentials
        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.user_exists())
        self.assertIn('confirm', response.context['delete_form'].errors)