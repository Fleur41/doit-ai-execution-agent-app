package com.fleur41.doit.ui

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.DirectionsRun
import androidx.compose.material.icons.rounded.Call
import androidx.compose.material.icons.rounded.CardGiftcard
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Flight
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.MedicalServices
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.material.icons.rounded.Restaurant
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.ShoppingCart
import androidx.compose.ui.graphics.vector.ImageVector
import com.fleur41.doit.data.TaskKind

val TaskKind.icon: ImageVector
    get() = when (this) {
        TaskKind.Call -> Icons.Rounded.Call
        TaskKind.Mail -> Icons.Rounded.Email
        TaskKind.Shop -> Icons.Rounded.ShoppingCart
        TaskKind.Money -> Icons.Rounded.Payments
        TaskKind.Learn -> Icons.Rounded.School
        TaskKind.Write -> Icons.Rounded.Edit
        TaskKind.Sport -> Icons.AutoMirrored.Rounded.DirectionsRun
        TaskKind.Health -> Icons.Rounded.MedicalServices
        TaskKind.Home -> Icons.Rounded.Home
        TaskKind.Food -> Icons.Rounded.Restaurant
        TaskKind.Travel -> Icons.Rounded.Flight
        TaskKind.People -> Icons.Rounded.Groups
        TaskKind.Code -> Icons.Rounded.Code
        TaskKind.Gift -> Icons.Rounded.CardGiftcard
        TaskKind.Link -> Icons.Rounded.Link
        TaskKind.Other -> Icons.Rounded.CheckCircle
    }
