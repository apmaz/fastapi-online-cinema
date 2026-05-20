from abc import ABC, abstractmethod


class EmailSenderInterface(ABC):

    @abstractmethod
    async def send_activation_email(self, email: str, activation_link: str) -> None:
        """
        Asynchronously send an account activation email.

        Args:
            email (str): The recipient's email address.
            activation_link (str): The activation link to include in the email.
        """
        pass

    @abstractmethod
    async def send_activation_complete_email(self, email: str, login_link: str) -> None:
        """
        Asynchronously send an email confirming that the account has been activated.

        Args:
            email (str): The recipient's email address.
            login_link (str): The login link to include in the email.
        """
        pass

    @abstractmethod
    async def send_password_reset_email(self, email: str, reset_link: str) -> None:
        """
        Asynchronously send a password reset request email.

        Args:
            email (str): The recipient's email address.
            reset_link (str): The password reset link to include in the email.
        """
        pass

    @abstractmethod
    async def send_password_reset_complete_email(
        self, email: str, login_link: str
    ) -> None:
        """
        Asynchronously send an email confirming that the password has been reset.

        Args:
            email (str): The recipient's email address.
            login_link (str): The login link to include in the email.
        """
        pass

    @abstractmethod
    async def send_reply_comment_email(
        self,
        email: str,
        comment_link: str,
        sender_user_email: str,
    ) -> None:
        """
        Asynchronously send an email notification about a reply left on the comment.

        Args:
            email (str): The recipient's email address.
            comment_link (str): TLink to the comment.
            sender_user_email (str): The sender's email address.
        """
        pass

    @abstractmethod
    async def send_like_comment_email(
        self,
        email: str,
        comment_link: str,
        sender_user_email: str,
    ) -> None:
        """
        Asynchronously send an email notification about a like reaction on a comment.

        Args:
            email (str): The recipient's email address.
            comment_link (str): TLink to the comment.
            sender_user_email (str): The sender's email address.
        """
        pass

    @abstractmethod
    async def notify_item_remove_from_order(self, email: str, movies_id: dict) -> None:
        """
        Asynchronously send an email notification about remove item (s) from order.

        Args:
            email (str): The recipient's email address.
            movies_id (dict): A dict of movies ids.
        """
        pass
