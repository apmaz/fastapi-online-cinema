from abc import ABC, abstractmethod

from psycopg2._psycopg import Decimal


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

    @abstractmethod
    async def notify_order_payment_mismatch_refund(
        self,
        order_id: int,
        refund_amount: Decimal,
        order_amount: Decimal,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's payment was
        refunded because the payment amount did not match the order amount.

        Args:
            order_id (int): The order's id.
            refund_amount (int): The refund amount.
            order_amount (int): The order amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        pass

    @abstractmethod
    async def notify_order_payment_success(
        self,
        order_id: int,
        payment_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was successful.

        Args:
            order_id (int): The order's id.
            payment_amount (int): The payment amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        pass

    @abstractmethod
    async def notify_order_payment_failed(
        self,
        order_id: int,
        order_total_amount: int,
        currency: str,
        error_message: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was failed.

        Args:
            order_id (int): The order's id.
            order_total_amount (int): The order total amount.
            currency (str): The currency of amount.
            error_message (str): The error message.
            email (str): The recipient's email address.
        """
        pass

    @abstractmethod
    async def notify_order_payment_expired(
        self,
        order_id: int,
        payment_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was expired.

        Args:
            order_id (int): The order's id.
            payment_amount (int): The payment amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        pass

    @abstractmethod
    async def notify_order_payment_refund(
        self,
        order_id: int,
        refund_amount: Decimal,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was refunded.

        Args:
            order_id (int): The order's id.
            refund_amount (int): The payment refund amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        pass
