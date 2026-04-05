/***************************************************************************
 *   Copyright (c) 2026                                                    *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include <algorithm>

#include "DrawViewOrdinateDimension.h"

using namespace TechDraw;

PROPERTY_SOURCE(TechDraw::DrawViewOrdinateDimension, TechDraw::DrawViewDimension)

const char* ordinateAxisEnums[] = {"X", "Y", nullptr};

DrawViewOrdinateDimension::DrawViewOrdinateDimension()
{
    static const char* group = "Ordinate";

    ADD_PROPERTY_TYPE(OriginReference,
                      (nullptr),
                      group,
                      App::Prop_None,
                      "Origin vertex reference for ordinate measurement");
    OriginReference.setScope(App::LinkScope::Global);

    ADD_PROPERTY_TYPE(TargetReference,
                      (nullptr),
                      group,
                      App::Prop_None,
                      "Target vertex reference for ordinate measurement");
    TargetReference.setScope(App::LinkScope::Global);

    Axis.setEnums(ordinateAxisEnums);
    ADD_PROPERTY_TYPE(Axis, (0L), group, App::Prop_None, "Ordinate axis");

    ADD_PROPERTY_TYPE(BaselineOffset, (12.0F), group, App::Prop_None, "Offset from origin to baseline");
    ADD_PROPERTY_TYPE(StackSpacing, (6.0F), group, App::Prop_None, "Spacing between ordinate labels");
    ADD_PROPERTY_TYPE(StackIndex, (0), group, App::Prop_None, "Stack index in ordinate set");
    ADD_PROPERTY_TYPE(ShowEndpointGlyph, (false), group, App::Prop_None, "Show preview endpoint glyph");
    ADD_PROPERTY_TYPE(HighlightOriginGlyph,
                      (false),
                      group,
                      static_cast<App::PropertyType>(App::Prop_Hidden | App::Prop_Transient),
                      "Highlight the origin glyph for move-origin interaction");

    Type.setValue("DistanceX");
    MeasureType.setValue("Projected");
}

double DrawViewOrdinateDimension::baselineFromOriginOffset(int axis,
                                                           const Base::Vector3d& origin,
                                                           double offset)
{
    // Canonical ordinate baseline mapping:
    // axis 1 (Y ordinate) -> baseline X = origin.x + offset
    // axis 0 (X ordinate) -> baseline Y = origin.y - offset
    return (axis == 1) ? (origin.x + offset) : (origin.y - offset);
}

double DrawViewOrdinateDimension::offsetFromOriginToBaseline(int axis,
                                                             const Base::Vector3d& origin,
                                                             double baseline)
{
    // Inverse of baselineFromOriginOffset().
    return (axis == 1) ? (baseline - origin.x) : (origin.y - baseline);
}

short DrawViewOrdinateDimension::mustExecute() const
{
    if (OriginReference.isTouched() || TargetReference.isTouched() || Axis.isTouched()
        || BaselineOffset.isTouched() || StackSpacing.isTouched() || StackIndex.isTouched()
        || ShowEndpointGlyph.isTouched() || HighlightOriginGlyph.isTouched()) {
        return 1;
    }

    return DrawViewDimension::mustExecute();
}

void DrawViewOrdinateDimension::onChanged(const App::Property* prop)
{
    if (prop == &Axis) {
        if (Axis.getValue() == 0) {
            Type.setValue("DistanceX");
        }
        else {
            Type.setValue("DistanceY");
        }
    }

    DrawViewDimension::onChanged(prop);
}

void DrawViewOrdinateDimension::syncReferencesFromProperties()
{
    auto* originObject = OriginReference.getValue();
    auto* targetObject = TargetReference.getValue();
    const auto& originSubs = OriginReference.getSubValues();
    const auto& targetSubs = TargetReference.getSubValues();

    if (!originObject || !targetObject || originSubs.empty() || targetSubs.empty()) {
        return;
    }

    ReferenceVector refs;
    refs.emplace_back(originObject, originSubs.front(), getDocument());
    refs.emplace_back(targetObject, targetSubs.front(), getDocument());

    setReferences2d(refs);
    setReferences3d({});
}

App::DocumentObjectExecReturn* DrawViewOrdinateDimension::execute()
{
    syncReferencesFromProperties();

    if (Axis.getValue() == 0) {
        Type.setValue("DistanceX");
    }
    else {
        Type.setValue("DistanceY");
    }

    App::DocumentObjectExecReturn* result = DrawViewDimension::execute();

    return result;
}
